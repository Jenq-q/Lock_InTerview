---
base_model: Qwen/Qwen2.5-1.5B-Instruct
library_name: peft
---

# Model Card: InterviewAI v5 LoRA Adapter

## 1. Summary
This adapter specializes `Qwen/Qwen2.5-1.5B-Instruct` for software interview Q/A generation quality in this project.

It is used for:
- role-aware interview question generation,
- expected-answer generation for generated questions,
- CV-driven interview pipelines with adaptive flow.

## 2. Model Details
| Item | Value |
|---|---|
| Base model | `Qwen/Qwen2.5-1.5B-Instruct` |
| License | `SEC2079BCT030-shristi-shahi (sagarmatha engineering college)` |
| Adapter method | LoRA (`peft`) |
| Task type | `CAUSAL_LM` |
| Inference mode | `true` |
| PEFT type | `LORA` |
| Rank `r` | `16` |
| Alpha | `32` |
| Dropout | `0.05` |
| Target modules | `q_proj, k_proj, v_proj, o_proj, gate_proj, up_proj, down_proj` |

Configuration source: `adapter_config.json`.

## 3. Why Adapter Instead of Full Fine-Tune
- Lower storage and deployment cost.
- Faster iteration for domain tuning.
- Easier compatibility with CPU-only Docker runs.
- Keeps base model reusable while injecting interview-domain behavior.

## 4. Intended Use
- Interview assistant workflows with advanced developer representation by a Sagarmatha Engineering College student.
- Mock interview generation and candidate evaluation support.
- Structured generation with fallback safeguards in `interview_assessment.py` and `cv_interview_pipeline.py`.

## 5. Out-of-Scope Use
- Final hiring decision automation without human review.
- Legal, medical, or safety-critical expert advice.
- OCR, document extraction, and frontend orchestration (outside this module scope).

## 6. Training Snapshot
| Item | Value |
|---|---|
| Dataset | `deployment/assets/v5.json` |
| Rows | `2169` |
| Main training summary | `../../docs/TRAINING_SUMMARY.md` |
| Config reference | `../../docs/TRAINING_CONFIG_USED.json` |

## 7. Runtime Integration
Default adapter path:
- `deployment/assets/model_adapter`

Typical invocation:
```powershell
.\deployment\.venv\Scripts\python.exe deployment\app\interview_assessment.py --question-mode generate --generate-model adapter --num-questions 5
```

Strict adapter-only generation:
```powershell
.\deployment\.venv\Scripts\python.exe deployment\app\interview_assessment.py --question-mode generate --generate-model adapter --require-model-generation --num-questions 5
```

## 8. Risks and Limitations
- Can still produce invalid structured JSON in generation mode; project has template fallback unless strict mode is enabled.
- Output quality varies by topic coverage and prompt specificity.
- Evaluation subsystem is heuristic; model confidence is not a calibrated probability.

## 9. Safety and Quality Controls in This Project
- Schema validation (`v2`) for JSON outputs.
- Generic-answer and repeated-answer penalties in evaluation pipeline.
- Adaptive difficulty adjustment in CV interview flow.
- Regression tests under `deployment/tests/`.

## 10. Compatibility Notes
- First run may download base model weights from Hugging Face if cache is empty.
- CPU-only Docker mode is supported; GPU is optional.
- Required Python packages are listed in `deployment/requirements.txt`.
