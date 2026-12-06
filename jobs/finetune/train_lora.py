"""M10t QLoRA / LoRA Fine-Tuning Script (supports GPU QLoRA and CPU LoRA fallback).

GPU default: Qwen/Qwen2.5-1.5B-Instruct with 4-bit NF4 QLoRA (r=16, alpha=32, lr=2e-4, 3 epochs).
CPU fallback: supports smaller open instruct model (e.g. Qwen/Qwen2.5-0.5B-Instruct) with assistant-only masked loss.
"""

from __future__ import annotations

import argparse
import json
import math
import platform
import time
from pathlib import Path
from typing import Any


def _train_cpu(
    *,
    train_file: str,
    eval_file: str,
    base_model: str,
    output_dir: str,
    epochs: int,
    lr: float,
    lora_r: int,
    max_seq_len: int,
    batch_size: int,
) -> dict[str, Any]:
    import torch
    from peft import LoraConfig, get_peft_model
    from torch.utils.data import DataLoader, Dataset
    from transformers import AutoModelForCausalLM, AutoTokenizer, get_cosine_schedule_with_warmup

    t0 = time.perf_counter()
    tokenizer = AutoTokenizer.from_pretrained(base_model, trust_remote_code=True)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token

    model = AutoModelForCausalLM.from_pretrained(
        base_model,
        torch_dtype=torch.float32,
        trust_remote_code=True,
    )
    peft_cfg = LoraConfig(
        r=lora_r,
        lora_alpha=lora_r * 2,
        lora_dropout=0.05,
        bias="none",
        task_type="CAUSAL_LM",
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj"],
    )
    model = get_peft_model(model, peft_cfg)
    trainable_params, total_params = model.get_nb_trainable_parameters()

    class ChatMaskDataset(Dataset):
        def __init__(self, path: str) -> None:
            self.items: list[dict[str, torch.Tensor]] = []
            for line in Path(path).read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                row = json.loads(line)
                msgs = row["messages"]
                prompt_text = tokenizer.apply_chat_template(
                    msgs[:-1], tokenize=False, add_generation_prompt=True
                )
                full_text = tokenizer.apply_chat_template(msgs, tokenize=False)
                prompt_ids = tokenizer(prompt_text, add_special_tokens=False)["input_ids"]
                full_ids = tokenizer(full_text, add_special_tokens=False)["input_ids"]
                ans_ids = full_ids[len(prompt_ids) :]
                if not ans_ids:
                    ans_ids = tokenizer(msgs[-1]["content"], add_special_tokens=False)["input_ids"]
                max_prompt = max(64, max_seq_len - len(ans_ids))
                kept_prompt = prompt_ids[:max_prompt]
                seq_ids = (kept_prompt + ans_ids)[:max_seq_len]
                labels = ([-100] * len(kept_prompt) + ans_ids)[:max_seq_len]
                self.items.append(
                    {
                        "input_ids": torch.tensor(seq_ids, dtype=torch.long),
                        "labels": torch.tensor(labels, dtype=torch.long),
                    }
                )

        def __len__(self) -> int:
            return len(self.items)

        def __getitem__(self, idx: int) -> dict[str, torch.Tensor]:
            return self.items[idx]

    def collate_fn(batch: list[dict[str, torch.Tensor]]) -> dict[str, torch.Tensor]:
        max_len = max(x["input_ids"].size(0) for x in batch)
        pad_id = tokenizer.pad_token_id or 0
        input_ids, attention_mask, labels = [], [], []
        for x in batch:
            pad_n = max_len - x["input_ids"].size(0)
            input_ids.append(torch.cat([x["input_ids"], torch.full((pad_n,), pad_id, dtype=torch.long)]))
            attention_mask.append(
                torch.cat([torch.ones_like(x["input_ids"]), torch.zeros(pad_n, dtype=torch.long)])
            )
            labels.append(torch.cat([x["labels"], torch.full((pad_n,), -100, dtype=torch.long)]))
        return {
            "input_ids": torch.stack(input_ids),
            "attention_mask": torch.stack(attention_mask),
            "labels": torch.stack(labels),
        }

    train_ds = ChatMaskDataset(train_file)
    eval_ds = ChatMaskDataset(eval_file)
    train_loader = DataLoader(train_ds, batch_size=batch_size, shuffle=True, collate_fn=collate_fn)
    eval_loader = DataLoader(eval_ds, batch_size=batch_size, shuffle=False, collate_fn=collate_fn)

    grad_accum = max(1, 4 // max(1, batch_size))
    optimizer = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=0.01)
    total_steps = max(1, math.ceil(len(train_loader) / grad_accum) * epochs)
    scheduler = get_cosine_schedule_with_warmup(
        optimizer, num_warmup_steps=max(1, int(total_steps * 0.05)), num_training_steps=total_steps
    )
    log_file = Path("docs/evidence/finetune_train.log")
    log_file.parent.mkdir(parents=True, exist_ok=True)
    log_lines: list[str] = []

    def _log(msg: str) -> None:
        print(msg, flush=True)
        log_lines.append(msg)
        log_file.write_text("\n".join(log_lines) + "\n", encoding="utf-8")

    def eval_loss() -> float:
        model.eval()
        losses = []
        with torch.no_grad():
            for batch in eval_loader:
                out = model(**batch)
                losses.append(float(out.loss.item()))
        return round(sum(losses) / max(1, len(losses)), 4)

    _log(f"Starting CPU LoRA: model={base_model}, train={len(train_ds)}, eval={len(eval_ds)}, epochs={epochs}, bs={batch_size}, accum={grad_accum}, trainable={trainable_params}/{total_params}")
    # Quick 16-example pre-eval to verify non-NaN loss without delaying training startup
    model.eval()
    pre_losses = []
    with torch.no_grad():
        for i, batch in enumerate(eval_loader):
            if i >= 16:
                break
            pre_losses.append(float(model(**batch).loss.item()))
    initial_eval_loss = round(sum(pre_losses) / max(1, len(pre_losses)), 4)
    _log(f"Initial eval_loss(n=16)={initial_eval_loss}")
    history: list[dict[str, Any]] = []
    for ep in range(1, epochs + 1):
        model.train()
        ep_losses: list[float] = []
        optimizer.zero_grad()
        for step, batch in enumerate(train_loader, start=1):
            out = model(**batch)
            (out.loss / grad_accum).backward()
            if step % grad_accum == 0 or step == len(train_loader):
                torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
                optimizer.step()
                scheduler.step()
                optimizer.zero_grad()
            val = float(out.loss.item())
            ep_losses.append(val)
            if step == 1 or step % 15 == 0 or step == len(train_loader):
                _log(f"[epoch {ep}/{epochs} step {step}/{len(train_loader)}] loss={val:.4f} elapsed={time.perf_counter()-t0:.1f}s")
        ev_l = eval_loss()
        history.append(
            {
                "epoch": ep,
                "train_loss": round(sum(ep_losses) / max(1, len(ep_losses)), 4),
                "eval_loss": ev_l,
            }
        )
        _log(f"Epoch {ep} summary: train_loss={history[-1]['train_loss']}, eval_loss={ev_l}")

    adapter_dir = Path(output_dir) / "adapter"
    adapter_dir.mkdir(parents=True, exist_ok=True)
    model.save_pretrained(adapter_dir)
    tokenizer.save_pretrained(adapter_dir)

    meta = {
        "hardware": f"CPU ({platform.processor() or 'x86_64'}, threads={torch.get_num_threads()})",
        "base_model": base_model,
        "train_examples": len(train_ds),
        "eval_examples": len(eval_ds),
        "lora_r": lora_r,
        "lora_alpha": lora_r * 2,
        "lora_dropout": 0.05,
        "target_modules": ["q_proj", "k_proj", "v_proj", "o_proj"],
        "learning_rate": lr,
        "epochs": epochs,
        "batch_size": batch_size,
        "max_seq_len": max_seq_len,
        "trainable_params": trainable_params,
        "total_params": total_params,
        "initial_eval_loss": initial_eval_loss,
        "final_eval_loss": history[-1]["eval_loss"] if history else initial_eval_loss,
        "history": history,
        "duration_seconds": round(time.perf_counter() - t0, 2),
        "adapter_dir": str(adapter_dir),
    }
    Path(output_dir, "train_metrics.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(f"Saved LoRA adapter to {adapter_dir} in {meta['duration_seconds']}s")
    return meta


def train(
    train_file: str = "jobs/finetune/data/train.jsonl",
    eval_file: str = "jobs/finetune/data/test.jsonl",
    base_model: str = "Qwen/Qwen2.5-1.5B-Instruct",
    output_dir: str = "models/weights/scorer-lora-qwen1.5b",
    epochs: int = 3,
    lr: float = 2e-4,
    lora_r: int = 16,
    max_seq_len: int = 512,
    batch_size: int = 4,
    force_cpu: bool = False,
) -> dict[str, Any]:
    import torch

    if force_cpu or not torch.cuda.is_available():
        return _train_cpu(
            train_file=train_file,
            eval_file=eval_file,
            base_model=base_model,
            output_dir=output_dir,
            epochs=epochs,
            lr=lr,
            lora_r=lora_r,
            max_seq_len=max_seq_len,
            batch_size=batch_size,
        )

    from datasets import load_dataset
    from peft import LoraConfig
    from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig
    from trl import SFTConfig, SFTTrainer

    ds = load_dataset("json", data_files={"train": train_file, "eval": eval_file})
    tokenizer = AutoTokenizer.from_pretrained(base_model, trust_remote_code=True)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token

    bnb_cfg = BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_quant_type="nf4",
        bnb_4bit_compute_dtype=torch.float16,
    )
    model = AutoModelForCausalLM.from_pretrained(
        base_model,
        quantization_config=bnb_cfg,
        device_map="auto",
        trust_remote_code=True,
    )

    peft_cfg = LoraConfig(
        r=lora_r,
        lora_alpha=lora_r * 2,
        lora_dropout=0.05,
        bias="none",
        task_type="CAUSAL_LM",
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
    )

    def format_chat(example):
        return {"text": tokenizer.apply_chat_template(example["messages"], tokenize=False)}

    train_ds = ds["train"].map(format_chat)
    eval_ds = ds["eval"].map(format_chat)

    sft_cfg = SFTConfig(
        output_dir=output_dir,
        num_train_epochs=epochs,
        per_device_train_batch_size=batch_size,
        gradient_accumulation_steps=4,
        learning_rate=lr,
        lr_scheduler_type="cosine",
        warmup_ratio=0.05,
        logging_steps=10,
        eval_strategy="epoch",
        save_strategy="epoch",
        fp16=True,
        max_seq_length=max_seq_len,
        dataset_text_field="text",
    )

    trainer = SFTTrainer(
        model=model,
        args=sft_cfg,
        train_dataset=train_ds,
        eval_dataset=eval_ds,
        peft_config=peft_cfg,
        processing_class=tokenizer,
    )
    trainer.train()

    merged_dir = Path(output_dir) / "merged"
    merged_dir.mkdir(parents=True, exist_ok=True)
    merged = trainer.model.merge_and_unload()
    merged.save_pretrained(merged_dir)
    tokenizer.save_pretrained(merged_dir)
    print(f"Saved merged LoRA model to {merged_dir}")
    return {"adapter_dir": str(merged_dir), "math_note": math.nan}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--train-file", default="jobs/finetune/data/train.jsonl")
    parser.add_argument("--eval-file", default="jobs/finetune/data/test.jsonl")
    parser.add_argument("--base-model", default="Qwen/Qwen2.5-1.5B-Instruct")
    parser.add_argument("--output-dir", default="models/weights/scorer-lora-qwen1.5b")
    parser.add_argument("--epochs", type=int, default=3)
    parser.add_argument("--lr", type=float, default=2e-4)
    parser.add_argument("--lora-r", type=int, default=16)
    parser.add_argument("--max-seq-len", type=int, default=512)
    parser.add_argument("--batch-size", type=int, default=4)
    parser.add_argument("--cpu", action="store_true")
    args = parser.parse_args()
    train(
        train_file=args.train_file,
        eval_file=args.eval_file,
        base_model=args.base_model,
        output_dir=args.output_dir,
        epochs=args.epochs,
        lr=args.lr,
        lora_r=args.lora_r,
        max_seq_len=args.max_seq_len,
        batch_size=args.batch_size,
        force_cpu=args.cpu,
    )
