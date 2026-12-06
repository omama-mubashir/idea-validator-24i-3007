"""Local OpenAI-compatible inference server for M10 base & LoRA-tuned HuggingFace models."""

from __future__ import annotations

import os
from contextlib import nullcontext
from typing import Any

import torch
from fastapi import FastAPI
from peft import PeftModel
from pydantic import BaseModel
from transformers import AutoModelForCausalLM, AutoTokenizer

BASE_MODEL = os.getenv("M10_HF_BASE_MODEL", "Qwen/Qwen2.5-0.5B-Instruct")
ADAPTER_DIR = os.getenv("M10_ADAPTER_DIR", "models/weights/scorer-lora-qwen0.5b/adapter")

app = FastAPI(title="M10 Local LoRA Server")

_tokenizer = None
_model = None


def _load_models() -> tuple[Any, Any]:
    global _tokenizer, _model
    if _model is not None:
        return _tokenizer, _model
    _tokenizer = AutoTokenizer.from_pretrained(BASE_MODEL, trust_remote_code=True)
    if _tokenizer.pad_token is None:
        _tokenizer.pad_token = _tokenizer.eos_token
    base = AutoModelForCausalLM.from_pretrained(BASE_MODEL, torch_dtype=torch.float32, trust_remote_code=True)
    _model = PeftModel.from_pretrained(base, ADAPTER_DIR)
    _model.eval()
    return _tokenizer, _model


class ChatReq(BaseModel):
    model: str = "scorer-lora@v1"
    messages: list[dict[str, str]]
    temperature: float = 0.1
    max_tokens: int = 160


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "base_model": BASE_MODEL, "adapter_dir": ADAPTER_DIR}


@app.post("/v1/chat/completions")
def chat_completions(req: ChatReq) -> dict[str, Any]:
    tok, mdl = _load_models()
    prompt = tok.apply_chat_template(req.messages, tokenize=False, add_generation_prompt=True)
    inputs = tok(prompt, return_tensors="pt", truncation=True, max_length=768)
    ctx = mdl.disable_adapter() if req.model == "base-model" else nullcontext()
    with torch.no_grad(), ctx:
        out_ids = mdl.generate(
            **inputs,
            max_new_tokens=req.max_tokens,
            do_sample=False,
            pad_token_id=tok.pad_token_id,
            eos_token_id=tok.eos_token_id,
        )
    gen_ids = out_ids[0][inputs["input_ids"].shape[1] :]
    text = tok.decode(gen_ids, skip_special_tokens=True).strip()
    return {
        "id": "chatcmpl-local",
        "object": "chat.completion",
        "model": req.model,
        "choices": [{"index": 0, "message": {"role": "assistant", "content": text}, "finish_reason": "stop"}],
    }


if __name__ == "__main__":
    import uvicorn

    _load_models()
    uvicorn.run(app, host="127.0.0.1", port=int(os.getenv("M10_LOCAL_PORT", "8099")))
