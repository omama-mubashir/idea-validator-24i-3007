# M10t Fine-Tuning Pipeline

- **Student:** Omama Mubashir (24I-3007, Section A)
- **Base model:** `Qwen/Qwen2.5-1.5B-Instruct`
- **Method:** QLoRA 4-bit NF4 (`r=16`, `lora_alpha=32`, `lora_dropout=0.05`, `lr=2e-4`, `epochs=3`, `batch_size=4`, `grad_accum=4`)

## Commands
```bash
# 1. Build 360-example dataset (288 train / 72 hand-checked test, split by idea_id)
python -m jobs.finetune.build_dataset

# 2. Train on Colab/Kaggle GPU (see jobs/finetune/colab_finetune.ipynb)
python jobs/finetune/train_lora.py --epochs 3 --lr 2e-4 --lora-r 16

# 3. Run model comparison on hand-checked test set
python -m jobs.finetune.evaluate_models
```

## Example Where Fine-Tuning Did Not Help
**Case:** *Legal/ToS Compliance Risk on Indirectly Worded Prompts* (e.g., an idea describing *"automated export of student profile dashboards from university portals lacking an API"*).
- **Why fine-tuning didn't help:** A 1.5B LoRA model trained on 288 single-dimension rubric snippets learns JSON formatting, evidence ID copying, and surface keyword cues (`scrape`, `paywall`) well, **but fails to infer unstated organizational ToS/privacy violations** when phrases are euphemized (*"automated export"* without the word *"scrape"*).
- **Mitigation in our architecture:** We do **not** rely on M10 alone for risk blocking — M9 explicit feature checks + M12 Guardrails + M11's deterministic Risk Gate handle hard legal/safety blockers deterministically.
