# Open-Weight LLM Setup & Licensing

AEGIS never requires OpenAI, Anthropic, Gemini, or any paid inference API.

## Verified Primary Model

- **Model**: `Qwen2.5-7B-Instruct`
- **Hugging Face Source**: https://huggingface.co/Qwen/Qwen2.5-7B-Instruct
- **Verified Ollama Tag**: `qwen2.5:7b-instruct`
- **Model License**: **Apache License 2.0** (commercial use, modification, and redistribution permitted under Apache 2.0 terms).
- **Important family license note**: Within Qwen2.5, the **7B** (and 0.5B, 1.5B, 14B, 32B) variants are licensed under Apache 2.0, while the **3B** and **72B** variants use a separate custom Qwen License. Always check each model's license before deploying.

## Verified Embedding Model

- **Model**: `sentence-transformers/all-MiniLM-L6-v2`
- **Dimension**: 384
- **License**: **Apache License 2.0**
- **Local fallback**: When `sentence-transformers` is not installed, AEGIS transparently falls back to a deterministic local 384-dim lexical feature-hash embedding (`local-feature-hash-384`) and explicitly flags `is_neural: false` in the API and UI.

## Option 1: Ollama (Recommended Default)

```bash
# 1. Install Ollama from https://ollama.com
# 2. Pull the verified Qwen2.5-7B-Instruct tag
ollama pull qwen2.5:7b-instruct

# 3. Configure .env
AEGIS_MODE=local
LLM_PROVIDER=ollama
LLM_MODEL=qwen2.5:7b-instruct
OLLAMA_BASE_URL=http://localhost:11434
```

## Option 2: Hugging Face Transformers (Local)

```bash
pip install -r backend/requirements-local-ai.txt
```

```env
AEGIS_MODE=local
LLM_PROVIDER=transformers
HF_MODEL_ID=Qwen/Qwen2.5-7B-Instruct
HF_DEVICE=auto
```

## Option 3: Compatible Local Server (vLLM / llama.cpp / LM Studio)

```env
AEGIS_MODE=local
LLM_PROVIDER=compatible_local
COMPATIBLE_LOCAL_BASE_URL=http://localhost:8080/v1
LLM_MODEL=qwen2.5:7b-instruct
```

## Running Without a GPU (CPU Inference)

- Demo Mode (`AEGIS_MODE=demo`) runs instantaneously on any CPU with zero model downloads.
- For live local inference on CPU-only machines:
  - Ollama automatically uses quantized weights (`Q4_K_M`, ~4.7 GB RAM). Expect slower token throughput on CPU compared to GPU (typically several seconds per planning call depending on CPU cores and RAM bandwidth).
  - Smaller Apache 2.0 alternatives such as `qwen2.5:1.5b-instruct` can be configured via `LLM_MODEL` for lighter hardware.
  - Raw PyTorch `transformers` CPU inference on 7B models requires significant RAM (~16+ GB) and is considerably slower than quantized Ollama.
