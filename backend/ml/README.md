# Optional Kaggle QLoRA Pipeline (Lightweight Architect AI Model)

The production backend already cuts **~80–90% of tokens** using the 0-token hybrid decision graph in `app/services/decision_graph.py`. If you later want to fine-tune a custom 3B instruct model on a free **Kaggle T4 GPU** (for example, after collecting real anonymized user flows), use these scripts:

## 1. Build the JSONL Dataset (0 API tokens)

```bash
cd backend
uv run python ml/build_dataset.py --output ml/data/architect_train.jsonl
```

For strong generalization across novel startup ideas, expand `SEED_IDEAS` (or distill 2k–10k examples from real anonymized blueprints / a teacher LLM) before training.

## 2. Install & Authenticate Kaggle CLI

```bash
pip install kaggle
# Place your kaggle.json token in ~/.kaggle/kaggle.json (Windows: %USERPROFILE%\.kaggle\kaggle.json)
```

## 3. Upload Dataset & Push Training Kernel

1. Upload `ml/data/architect_train.jsonl` as a private Kaggle dataset (`architect-ai-dataset`).
2. Replace `REPLACE_WITH_KAGGLE_USERNAME` in `ml/kernel-metadata.json`.
3. Install `transformers peft trl bitsandbytes datasets accelerate` at the start of your Kaggle notebook/kernel environment and run:

```bash
kaggle kernels push -p ml
```

## 4. Deploy the Resulting LoRA Adapter

Vercel serverless cannot run local PyTorch/GGUF weights. Host the trained adapter on:
- **Fireworks AI** (serverless LoRA deployment — point `FIREWORKS_FAST_MODEL` to your deployed adapter ID), or
- A small separate VPS running **Ollama / llama.cpp** (quantize to GGUF Q4 and set `FIREWORKS_API_URL` to its OpenAI-compatible endpoint).
