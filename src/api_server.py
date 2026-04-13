# /// script
# requires-python = ">=3.10"
# dependencies = [
#     "fastapi",
#     "uvicorn",
#     "python-multipart",
#     "torch",
#     "torchvision",
#     "transformers>=4.45.0",
#     "pillow",
#     "accelerate",
#     "qwen-vl-utils",
#     "mineru-vl-utils @ git+https://github.com/opendatalab/mineru-vl-utils.git",
# ]
# ///

import io
import torch
import warnings
from PIL import Image
from fastapi import FastAPI, UploadFile, File
from fastapi.responses import JSONResponse
import uvicorn

# -----------------
# 1. Khởi tạo Model
# -----------------
warnings.filterwarnings("ignore")
from transformers import AutoProcessor, Qwen2VLForConditionalGeneration
from mineru_vl_utils import MinerUClient
from mineru_vl_utils.post_process import json2md

print("🚀 Khởi động Server. Đang load MinerU2.5-Pro vào GPU...")
# Load vào CUDA (FPT Cloud thường dùng card NVIDIA)
device_map = "auto"
try:
    if torch.cuda.is_available():
        print(f"GPU Detected: {torch.cuda.get_device_name(0)}")
except:
    pass

model = Qwen2VLForConditionalGeneration.from_pretrained(
    "opendatalab/MinerU2.5-Pro-2604-1.2B",
    torch_dtype=torch.float16,
    device_map=device_map
)
processor = AutoProcessor.from_pretrained(
    "opendatalab/MinerU2.5-Pro-2604-1.2B",
    use_fast=True
)

if not hasattr(model.config, 'max_position_embeddings'):
    model.config.max_position_embeddings = 32768

client = MinerUClient(
    backend="transformers",
    model=model,
    processor=processor,
    image_analysis=False
)
print("✅ MinerU đã sẵn sàng phục vụ API!")

# -----------------
# 2. Khởi tạo FastAPI
# -----------------
app = FastAPI(
    title="OCR & Document Parsing API (FPT Server)",
    description="Microservice bọc MinerU xử lý Hoá Đơn / Bảng Giá cho Hackathon",
    version="1.0"
)

@app.post("/api/v1/extract")
async def extract_document(file: UploadFile = File(...)):
    if not file.content_type.startswith("image/"):
        return JSONResponse(status_code=400, content={"error": "File tải lên không phải là định dạng hình ảnh (jpg/png)."})
    
    try:
        # Đọc dữ liệu blob từ request
        contents = await file.read()
        image = Image.open(io.BytesIO(contents)).convert("RGB")
        
        # Đưa vào AI xử lý
        res = client.two_step_extract(image)
        md_res = json2md(res)
        
        return {
            "status": "success",
            "filename": file.filename,
            "markdown": md_res,
            "raw_json": res # Trả lại layer json gốc lỡ như sau này Frontend vẽ bounding box
        }
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})

@app.get("/health")
def health_check():
    return {"status": "ok", "gpu": torch.cuda.is_available()}

if __name__ == "__main__":
    # Để hứng traffic ngoài vào container, host phải là '0.0.0.0'
    uvicorn.run(app, host="0.0.0.0", port=8000)
