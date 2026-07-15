import dlib
import face_recognition

# 检查 dlib 是否使用 CUDA
try:
    use_cuda = dlib.DLIB_USE_CUDA
    print(f"DLIB_USE_CUDA: {use_cuda}")
    if use_cuda:
        print("✅ dlib 已启用 CUDA，GPU 加速就绪！")
        # 可以尝试获取 CUDA 设备数量等信息（如果 dlib 提供此功能）
    else:
        print("❌ dlib 未启用 CUDA，仍在 CPU 上运行。")
except AttributeError:
    print("❌ 无法检查 DLIB_USE_CUDA 属性，请确认 dlib 是否正确编译。")