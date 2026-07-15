# 智能监控系统 (Smart Surveillance System)

基于 YOLO + 人脸识别的多摄像头人体检测与监控系统。

## ✨ 功能

- 🎯 **人体检测** — YOLOv5 / YOLO26 GPU 加速实时检测
- 👤 **人脸识别** — face_recognition + dlib 人脸库
- 👁️ **眼睁闭检测** — EAR 算法检测闭眼状态
- 📹 **多摄像头支持** — 命令行参数指定摄像头ID和分辨率
- 🎙️ **音视频同步录制** — pyaudio + OpenCV + FFmpeg 流复制合并
- 📊 **考勤记录** — 自动记录检测到的人员和时间
- 🔄 **进程守护** — 子进程崩溃自动重启，ESC 一键退出

## 🏗️ 架构

```
main-多线程人体检测-自动启动.py          ← 进程管理器（守护进程）
    │
    └──→ 多线程-人体检测-GPU-YOLO26.py   ← 主程序（1507行）
            ├── YOLO26 人体检测（GPU加速）
            ├── face_recognition 人脸识别
            ├── 眼睁闭状态检测
            ├── 多线程音视频录制
            ├── FFmpeg 合并
            └── 考勤记录 → Attendance.csv
```

## 🚀 快速开始

### 环境要求

- Windows 10/11
- Python 3.9+
- NVIDIA GPU（可选，用于加速检测）

### 安装依赖

```bash
pip install opencv-python face-recognition dlib
pip install imutils moviepy pyaudio
pip install psutil wmi
pip install ultralytics  # YOLO26
```

### 运行

```bash
# 使用默认摄像头（ID=0）
python 多线程-人体检测-GPU-YOLO26.py

# 指定摄像头和分辨率
python 多线程-人体检测-GPU-YOLO26.py --camera-id 1 --width 1280 --height 720

# 使用进程管理器（自动重启）
python main-多线程人体检测-自动启动.py
```

### 人脸库配置

将人脸图片放入 `face_db/<人名>/` 目录：

```
face_db/
├── whm/
│   ├── whm.jpg
│   ├── whm2.jpg
│   └── whm3.jpg
└── cl/
    └── cl.jpg
```

人员名称映射在 `name.txt` 中配置。

## 📁 项目结构

| 目录/文件 | 说明 |
|-----------|------|
| `多线程-人体检测-GPU-YOLO26.py` | 核心检测程序 |
| `main-多线程人体检测-自动启动.py` | 进程守护管理器 |
| `global_shared_config.py` | 进程间共享内存通信 |
| `face-recongnition-gpu-test.py` | GPU 人脸识别测试 |
| `人眼睁闭状态识别.py` | 闭眼检测 |
| `face_db/` | 人脸特征库 |
| `models/` | YOLO 模型定义 |
| `utils/` | YOLOv5 工具函数 |
| `font/` | 中文字体 |

## 📝 更新日志

- **2026-07-15**: 进程管理器引入 threading.Event 即时唤醒，支持退出超时
- **2026-07-14**: 多线程音视频录制、FFmpeg 流复制合并、断点续传
- **2026-02-22**: 新增人脸识别检测
- **2026-02-20**: OpenCV 窗口支持中文显示
- **2026-02-15**: 增加 GPU 性能检测
- **2026-02-03**: 增加 GPU 处理支持
- **2026-01-27**: 命令行参数支持摄像头 ID 和分辨率

## 📊 项目分析评估

> 分析时间：2026-07-15 | 分析范围：120 个源文件，31,340 行代码 | 综合评分：**4.7/10** 🟡

### 综合评分

| 维度 | 评分 | 说明 |
|:---|---:|:---|
| 🎯 **功能完整度** | 8/10 | 检测→识别→录制→合并→守护，功能链完整 |
| 🏗️ **架构设计** | 4/10 | 单体巨石架构，全局变量泛滥（17个global） |
| 📝 **代码质量** | 4/10 | 命名混乱、重复代码多、无单元测试 |
| 🔒 **安全性** | 7/10 | 无硬编码凭证，但考勤数据含隐私信息 |
| 🔧 **可维护性** | 3/10 | 紧耦合、Windows-only、无配置化 |
| 📚 **文档** | 5/10 | README 完善，缺依赖列表和架构图 |
| 🌍 **可移植性** | 2/10 | 深度绑定 Windows API（wmi/win32gui/mmap） |

### ✅ 代码亮点

- **健壮的错误处理** — `move_with_retry` 重试20次 + `cleanup_resources()` 分级资源清理
- **断点续传机制** — `scan_and_enqueue_pending_merges()` 自动扫描遗留未合并文件
- **进程守护设计** — `threading.Event` 即时唤醒，避免轮询空转；子进程崩溃自动重启
- **详细更新日志** — 主文件注释记录了 2 年 15+ 个版本变更历史
- **人脸检测线程封装** — `DetectionThread` 类设计合理，队列模式解耦检测与显示

### ⚠️ 已知问题

#### 🔴 严重

| # | 问题 | 文件 | 影响 |
|---|------|------|------|
| 1 | `markAttendance` 函数对象被写入 CSV | `Attendance.csv` | 考勤记录部分无效，出现 `<function markAttendance at 0x...>` 行 |

#### 🟡 中等

| # | 问题 | 详情 |
|---|------|------|
| 2 | 代码重复率 ~70% | 12 个"多线程人体检测"变体脚本，核心逻辑高度重叠 |
| 3 | 缺乏依赖管理 | 无 `requirements.txt`，无法 `pip install -r` 一键安装 |
| 4 | 隐私数据暴露 | `Attendance.csv` 包含真实姓名（王辉明、陈榴）和精确时间戳 |

#### 🟢 轻微

| # | 问题 | 详情 |
|---|------|------|
| 5 | 临时文件污染 | `tmp4rqdvolp` 临时文件 + `1.py` 无意义文件名提交到仓库 |
| 6 | 文件命名混乱 | `1.py` 不具描述性；`测试多个摄像头/` 目录与文件重复 |
| 7 | 无单元测试 | 全部 120 个文件零测试覆盖 |
| 8 | Windows 深度绑定 | 依赖 `wmi`、`win32gui`、`mmap` tagname、`sys.coinit_flags`，无法跨平台 |

### 🏗️ 架构问题

**全局变量地狱**：主文件包含 17 个全局变量，全项目 139 处 `global` 声明，线程安全隐患严重。

```python
# 当前架构（单体巨石）
1个1507行主文件 = YOLO检测 + 人脸识别 + 音频录制 
                 + 视频编码 + FFmpeg合并 + 考勤
                 + GPU监控 + 硬件监控 + 错误处理 + 资源清理
```

**进程守护架构**（✅ 设计良好）：
```
main-自动启动.py (守护进程, 243行)
  ├── mmap 共享内存 → 跨进程退出信号
  ├── threading.Event → 即时唤醒
  └── 子进程崩溃自动重启（最多20次）
        └──→ 多线程-人体检测-GPU-YOLO26.py
```

### 🔧 改进路线图

#### 短期（P0，1-2天）
- [x] ~~上传至 GitHub~~ ✅
- [ ] 修复 Attendance.csv 写入 bug
- [ ] 添加 `requirements.txt`
- [ ] 清理 12 个旧版检测脚本副本
- [ ] 删除临时文件（`tmp4rqdvolp`、`1.py`）
- [ ] 考勤数据匿名化处理

#### 中期（P1，1周）
- [ ] 拆分主文件：`detector.py` / `recorder.py` / `face_recognizer.py` / `merger.py`
- [ ] 提取 `config.yaml` 参数配置化
- [ ] 用 `logging` 模块替代手写 `saveLogs()`
- [ ] 编写基础 smoke test

#### 长期（P2，1月+）
- [ ] 跨平台抽象层：`platform/windows.py` + `platform/linux.py`
- [ ] `multiprocessing.Pipe` 替代 Windows mmap
- [ ] Docker 容器化部署
- [ ] GitHub Actions CI/CD

---

## 👤 作者

**whm (王辉明)**

---

*项目开发历时 2 年（2024.07 — 2026.07）*
