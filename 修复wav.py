#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
音频修复工具（增强版）
使用 FFmpeg 修复损坏的 WAV 文件。
1. 先尝试常规 WAV 修复（-f wav）
2. 若失败，自动尝试以原始 PCM 格式读取，组合多种常见参数
3. 支持强制修复、指定输出文件

用法:
    python fix_audio.py <input.wav> [output.wav] [--force] [--trim SECONDS]

示例:
    python fix_audio.py broken.wav
    python fix_audio.py broken.wav recovered.wav --force
    python fix_audio.py broken.wav --trim 0.5   # 跳过前0.5秒杂音
"""

import os
import sys
import subprocess
import argparse
import wave
import shutil

# ===================== 默认待修复文件路径 =====================
DEFAULT_INPUT = r"F:\PycharmProjects\untitled\runs\detect\audio\2026-07-14 06_23_36-cam0.wav"
# ===========================================================

# 常见的原始 PCM 参数组合 (采样率, 声道数, 位深格式)
COMMON_RAW_CONFIGS = [
    (48000, 1, 's16le'),
    (48000, 2, 's16le'),
    (44100, 1, 's16le'),
    (44100, 2, 's16le'),
    (16000, 1, 's16le'),
    (8000, 1, 's16le'),
    (48000, 1, 'u8'),      # 8-bit 单声道
    (44100, 1, 'u8'),
    (16000, 1, 'u8'),
]


def check_ffmpeg():
    """检查 FFmpeg 是否在系统 PATH 中"""
    try:
        subprocess.run(['ffmpeg', '-version'], capture_output=True, check=True)
        return True
    except:
        return False


def is_valid_wav(filepath):
    """检查文件是否为有效的 WAV 文件（至少包含有效头部和帧）"""
    try:
        with wave.open(filepath, 'rb') as wf:
            return wf.getnframes() > 0
    except:
        return False


def run_ffmpeg(cmd, timeout=60):
    """
    执行 FFmpeg 命令，返回 (success, stdout, stderr)
    """
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return proc.returncode == 0, proc.stdout, proc.stderr
    except subprocess.TimeoutExpired:
        return False, "", "Timeout"
    except Exception as e:
        return False, "", str(e)


def repair_audio_raw(input_wav, output_wav, sample_rate, channels, format_name, trim_seconds=0):
    """
    使用原始 PCM 格式尝试修复
    """
    cmd = [
        'ffmpeg', '-y',
        '-f', format_name,
        '-ar', str(sample_rate),
        '-ac', str(channels),
        '-i', input_wav
    ]
    # 如果需要跳过开头（修剪杂音）
    if trim_seconds > 0:
        cmd.extend(['-ss', str(trim_seconds)])
    cmd.extend([
        '-acodec', 'pcm_s16le',
        output_wav
    ])
    success, _, stderr = run_ffmpeg(cmd)
    if success and os.path.exists(output_wav) and os.path.getsize(output_wav) > 44:
        if is_valid_wav(output_wav):
            return True
        else:
            # 生成的文件头部可能仍无效，但可能实际有数据，我们保留
            # 但最好还是视为失败，因为无法播放
            return False
    return False


def repair_audio(input_wav, output_wav=None, force=False, trim_seconds=0):
    """
    主修复函数：
    1. 如果输入文件有效且不强制，直接复制或返回。
    2. 否则先尝试常规 WAV 修复（-f wav）。
    3. 若失败，逐一尝试原始 PCM 格式组合。
    返回 (success, output_path, message)
    """
    if not os.path.exists(input_wav):
        return False, None, f"输入文件不存在: {input_wav}"

    if not check_ffmpeg():
        return False, None, "FFmpeg 未安装或不在 PATH 中，请先安装 FFmpeg。"

    # 检查输入是否已经是有效 WAV（除非强制修复）
    if not force and is_valid_wav(input_wav):
        print(f"[信息] 文件 '{input_wav}' 已经是有效的 WAV 格式，无需修复。")
        if output_wav is None:
            return True, input_wav, "文件有效，无需修复"
        else:
            try:
                shutil.copy2(input_wav, output_wav)
                return True, output_wav, "已验证有效，已复制到目标"
            except Exception as e:
                return False, None, f"复制文件失败: {e}"

    # 生成输出文件名
    if output_wav is None:
        base, ext = os.path.splitext(input_wav)
        output_wav = f"{base}_fixed{ext}"

    if os.path.exists(output_wav):
        print(f"[提示] 输出文件已存在，将被覆盖: {output_wav}")

    # ---------- 尝试 1：常规 WAV 修复 ----------
    print("[修复] 尝试常规 WAV 方式修复...")
    cmd_wav = [
        'ffmpeg', '-y',
        '-f', 'wav',
        '-i', input_wav,
        '-acodec', 'pcm_s16le',
        '-ar', '48000',          # 默认输出参数，可根据需要调整
        '-ac', '1',
        output_wav
    ]
    success, _, stderr = run_ffmpeg(cmd_wav)
    if success and os.path.exists(output_wav) and os.path.getsize(output_wav) > 44:
        if is_valid_wav(output_wav):
            print(f"[成功] 常规 WAV 修复成功: {output_wav}")
            return True, output_wav, "修复成功 (WAV)"
        else:
            print(f"[警告] 常规 WAV 生成的文件无效，尝试原始格式...")
    else:
        print(f"[信息] 常规 WAV 修复失败 (FFmpeg 错误: {stderr[:200]})，尝试原始格式...")

    # ---------- 尝试 2：原始 PCM 格式组合 ----------
    print("[修复] 尝试原始 PCM 格式...")
    for sr, ch, fmt in COMMON_RAW_CONFIGS:
        # 临时文件名，避免冲突
        temp_out = f"{os.path.splitext(output_wav)[0]}_raw_{sr}_{ch}_{fmt}.wav"
        print(f"  尝试: {sr}Hz, {ch}声道, {fmt}")
        if repair_audio_raw(input_wav, temp_out, sr, ch, fmt, trim_seconds):
            # 如果成功，将临时文件重命名为目标文件
            if os.path.exists(output_wav):
                os.remove(output_wav)
            shutil.move(temp_out, output_wav)
            print(f"[成功] 使用原始 PCM 格式修复成功: {output_wav} (参数: {sr}Hz, {ch}ch, {fmt})")
            return True, output_wav, f"修复成功 (原始 PCM: {sr}Hz, {ch}ch, {fmt})"
        else:
            # 删除临时文件（如果存在）
            if os.path.exists(temp_out):
                os.remove(temp_out)

    # 所有尝试都失败
    print("[错误] 所有修复尝试均失败。")
    return False, None, "所有修复尝试失败"


def main():
    parser = argparse.ArgumentParser(
        description="使用 FFmpeg 修复损坏的 WAV 音频文件（增强版）",
        epilog="如果未指定输出文件，则自动在输入文件名后加 '_fixed'"
    )
    parser.add_argument('input', nargs='?', help="需要修复的音频文件路径（可选，若省略则使用默认路径）")
    parser.add_argument('output', nargs='?', help="修复后的输出文件路径（可选）")
    parser.add_argument('--force', action='store_true', help="强制修复，即使输入文件看似有效也执行")
    parser.add_argument('--trim', type=float, default=0.0,
                        help="在开头修剪 N 秒（用于去除因损坏头部产生的杂音，默认 0）")
    args = parser.parse_args()

    # 确定输入文件
    input_file = args.input if args.input else DEFAULT_INPUT
    if not input_file:
        print("错误：未指定输入文件且无默认文件。")
        sys.exit(1)

    # 执行修复
    success, out_path, msg = repair_audio(input_file, args.output, args.force, args.trim)
    if success:
        print(f"修复成功，输出文件: {out_path}")
        sys.exit(0)
    else:
        print(f"修复失败: {msg}")
        sys.exit(1)


if __name__ == "__main__":
    main()