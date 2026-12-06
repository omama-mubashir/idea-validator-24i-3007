"""M10t QLoRA / LoRA Fine-Tuning Script (run on Colab/Kaggle free T4 GPU).

Model: Qwen/Qwen2.5-1.5B-Instruct (1.5B open model, within 1B-3B requirement)
Settings recorded in repo:
  - LoRA rank r=16, lora_alpha=32, lora_dropout=0.05
  - Learning rate: 2e-4, cosine schedule, warmup_ratio=0.05
  - Epochs: 3, per_device_train_batch_size=4, gradient_accumulation_steps=4
"""

from __future__ import annotations

import argparse
from pathlib import Path


def train(
    train_file: str = "jobs/finetune/data/train.jsonl",
    eval_file: str = "jobs/finetune/data/test.jsonl",
    base_model: str = "Qwen/Qwen2.5-1.5B-Instruct",
    output_dir: str = "models/weights/scorer-lora-qwen1.5b",
    epochs: int = 3,
    lr: float = 2e-4,
    lora_r: int = 16,
) -> None:
    import torch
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
        per_device_train_batch_size=4,
        gradient_accumulation_steps=4,
        learning_rate=lr,
        lr_scheduler_type="cosine",
        warmup_ratio=0.05,
        logging_steps=10,
        eval_strategy="epoch",
        save_strategy="epoch",
        fp16=True,
        max_seq_length=1024,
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


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--train-file", default="jobs/finetune/data/train.jsonl")
    parser.add_argument("--eval-file", default="jobs/finetune/data/test.jsonl")
    parser.add_argument("--base-model", default="Qwen/Qwen2.5-1.5B-Instruct")
    parser.add_argument("--output-dir", default="models/weights/scorer-lora-qwen1.5b")
    parser.add_argument("--epochs", type=int, default=3)
    parser.add_argument("--lr", type=float, default=2e-4)
    parser.add_argument("--lora-r", type=int, default=16)
    args = parser.parse_args()
    train(
        train_file=args.train_file,
        eval_file=args.eval_file,
        base_model=args.base_model,
        output_dir=args.output_dir,
        epochs=args.epochs,
        lr=args.lr,
        lora_r=args.lora_r,
    )
