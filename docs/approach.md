# Phương pháp Kỹ thuật

Tài liệu mô tả các kỹ thuật, mô hình và công cụ dự kiến sử dụng trong hệ thống Agentic RAG.

## 1. Truy vấn & Retrieval

### HyDE (Hypothetical Document Embeddings)
- Sinh một "văn bản giả định" mang cùng ý nghĩa với câu truy vấn của người dùng.
- Dùng embedding của văn bản giả định để tìm kiếm trong vector store thay vì embedding trực tiếp của câu hỏi.
- **Lý do dùng:** câu hỏi thường ngắn, thiếu ngữ cảnh; văn bản giả lập gần hơn về mặt phân phối với nội dung trong corpus → cải thiện recall.

### Hybrid Retrieval (gợi ý bổ sung)
- Kết hợp **dense** (embedding) + **sparse** (BM25) để cân bằng ngữ nghĩa và từ khóa.
- Merge bằng Reciprocal Rank Fusion (RRF).

## 2. Orchestration

### Orchestrator / Subagent Pattern
- **Orchestrator (LLM lớn):** lập kế hoạch, phân rã truy vấn, điều phối subagent, tổng hợp kết quả cuối.
- **Subagent (LLM nhỏ hơn hoặc chuyên dụng):** thực hiện các tác vụ con — retrieve, summarize, verify, rerank.
- Ưu điểm: giảm chi phí, tăng tính mô-đun, dễ debug từng bước.

## 3. Mô hình Ngôn ngữ

### Fine-tuning
| Giai đoạn | Mô hình | Hạ tầng | Mục tiêu |
|---|---|---|---|
| Pilot | `gemma2:2b` (SLM) | Local | Xác nhận pipeline fine-tune chạy được, debug nhanh. |
| Production | `gemma3:27b` hoặc tương đương | Cloud (GPU) | Fine-tune trên tập dữ liệu domain đầy đủ. |

> **Lưu ý:** tên model trên là mục tiêu — chốt lại khi test thực tế.

### Nén mô hình
- Sau khi fine-tune, áp dụng **NVFP4** (4-bit floating point của NVIDIA) để giảm kích thước và tăng throughput inference.
- Quantization-aware evaluation để đảm bảo chất lượng không giảm quá ngưỡng chấp nhận được.

### In-Place Test-Time Training (ByteDance)
Kỹ thuật "Learning during Inference" — cho phép model tự điều chỉnh một phần trọng số ngay khi suy luận, dựa trên ngữ cảnh hiện tại.

#### Cơ chế hoạt động
- **TTT update trọng số per-session** dựa trên context hiện tại (query + retrieved documents + history).
- Sau mỗi session phải **reset về base weights** để tránh rò rỉ ngữ cảnh giữa các phiên khác nhau.
- **Cơ chế reset:** lưu **delta** (phần trọng số thay đổi) thay vì copy full weights, giúp tiết kiệm bộ nhớ đáng kể — đặc biệt quan trọng với model cỡ lớn như `gemma3:27b`.

#### Tích hợp vào pipeline (Hướng 2 — TTT tại Orchestrator)
- **Chỉ apply TTT cho Orchestrator LLM**; các Subagent vẫn giữ nguyên trạng thái **stateless** để đảm bảo tính mô-đun và khả năng tái sử dụng.
- **Flow:**
  1. Nhận query + retrieved context từ lớp retrieval.
  2. Thực hiện **TTT micro-update** trên Orchestrator dựa trên ngữ cảnh vừa nhận.
  3. Orchestrator điều phối subagent với **domain awareness tốt hơn** nhờ trọng số đã được điều chỉnh.
  4. Tổng hợp kết quả từ các subagent và trả lời.
- **Lưu ý:** nếu dùng `gemma3:27b`, chi phí reset mỗi session (kể cả khi chỉ lưu delta) cần được **đánh giá kỹ** về mặt latency và bộ nhớ trước khi đưa vào production.

#### Bài toán TTT giải quyết trong pipeline
- **Domain adaptation tức thì:** Orchestrator hiểu sub-domain chuyên biệt ngay trong session mà không cần fine-tune lại toàn bộ model.
- **Long-context coherence:** duy trì nhất quán trong multi-turn conversation nhờ trọng số tích lũy context của cả session, thay vì chỉ dựa vào context window.

#### Những gì TTT KHÔNG giải quyết (phân biệt rõ scope)
| Vấn đề | Giải pháp tương ứng (không phải TTT) |
|---|---|
| Recall thấp | HyDE + Hybrid Retrieval |
| Rerank kém | Cross-encoder reranker |
| Hallucination | RAGAS/DeepEval + verify subagent |
| Latency cao | NVFP4 quantization + model nhỏ hơn |

> TTT là một **lớp bổ sung** cho khả năng thích ứng ngữ cảnh, không thay thế các thành phần cốt lõi của pipeline RAG.

## 4. Reranking

- Sau retrieval ban đầu (top-k lớn, ví dụ k=50), dùng một **cross-encoder nhỏ** để rerank xuống top-n (ví dụ n=5–10).
- Ưu tiên model có thể chạy trên **CPU** để giảm chi phí inference.
- Ứng viên: `bge-reranker-v2-m3`, `jina-reranker-v2`, hoặc model chuyên dụng cho tiếng Việt.

## 5. Benchmark & Đánh giá

| Công cụ | Mục đích |
|---|---|
| **RAGAS** | Faithfulness, answer relevancy, context precision/recall. |
| **DeepEval** | Unit-test style cho LLM output, hallucination detection. |

- Chạy benchmark tự động sau mỗi thay đổi pipeline lớn.
- Lưu kết quả để so sánh A/B giữa các cấu hình.

## 6. Thứ tự thực thi (đề xuất)

1. Xây pipeline retrieval cơ bản (dense + BM25 + RRF).
2. Thêm HyDE ở lớp query.
3. Tích hợp reranker.
4. Dựng Orchestrator/Subagent.
5. Fine-tune SLM trên dữ liệu domain.
6. Benchmark, iterate.
7. Scale lên LLM + NVFP4 nếu còn thời gian.

> **Nhánh thử nghiệm song song (không nằm trên critical path):**
> - **In-Place TTT tại Orchestrator** — gợi ý thử **sau bước 6 (Benchmark)** để có baseline so sánh. Nếu kết quả cải thiện rõ rệt về domain adaptation / long-context coherence mà chi phí reset chấp nhận được, cân nhắc đưa vào pipeline chính ở bước 7.
