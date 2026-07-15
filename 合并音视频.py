from moviepy.editor import *
def mergeMP4andAudio(mp4_filename, wav_filename, mp4_audio_filename):
    try:
        # 读取音频和视频
        audioclip = AudioFileClip(wav_filename)
        videoclip = VideoFileClip(mp4_filename)

        print(f"视频原始时长: {videoclip.duration:.2f}秒, 音频时长: {audioclip.duration:.2f}秒")

        # 计算调整比例，使视频匹配音频时长
        speed_factor = videoclip.duration / audioclip.duration

        # 调整视频速度以匹配音频时长
        if abs(speed_factor - 1.0) > 0.01:  # 如果时长差异超过1%
            print(f"调整视频速度，因子: {speed_factor:.3f}")

            # 方法1: 调整视频播放速度（视频内容会加速/减速）
            adjusted_video = videoclip.fx(vfx.speedx, speed_factor)

            # 方法2: 或者可以通过调整帧率（视频内容时长变化但播放速度不变）
            # 注意：这会改变视频播放速度
            # adjusted_video = videoclip.set_fps(videoclip.fps * speed_factor)

            # 确保调整后的视频时长与音频一致
            if abs(adjusted_video.duration - audioclip.duration) > 0.1:
                print(
                    f"警告：调整后视频时长({adjusted_video.duration:.2f}s)与音频时长({audioclip.duration:.2f}s)仍有差异")
                # 可以进行微调
                if adjusted_video.duration > audioclip.duration:
                    adjusted_video = adjusted_video.subclip(0, audioclip.duration)
                else:
                    # 如果视频较短，可以循环或添加黑帧
                    from moviepy.editor import concatenate_videoclips
                    adjusted_video = concatenate_videoclips([adjusted_video,
                                                             adjusted_video.subclip(0,
                                                                                    audioclip.duration - adjusted_video.duration)])
        else:
            print("视频和音频时长接近，无需大幅调整")
            adjusted_video = videoclip

        # 为调整后的视频设置音频
        # 先确保音频时长与视频完全匹配
        if abs(adjusted_video.duration - audioclip.duration) > 0.01:
            print(f"微调音频时长以匹配视频: {audioclip.duration:.2f}s -> {adjusted_video.duration:.2f}s")
            audioclip = audioclip.subclip(0, min(audioclip.duration, adjusted_video.duration))

        # 合并视频和音频
        final_clip = adjusted_video.set_audio(audioclip)

        # 写入输出文件
        print(f"输出视频时长: {final_clip.duration:.2f}秒")
        final_clip.write_videofile(
            mp4_audio_filename,
            codec='libx264',  # 使用更通用的编码器
            audio_codec='aac',
            bitrate='5000k',
            fps=adjusted_video.fps if hasattr(adjusted_video, 'fps') else videoclip.fps
        )

        # 清理资源
        for clip in [audioclip, videoclip, adjusted_video, final_clip]:
            if clip is not videoclip:  # 避免重复关闭
                try:
                    clip.close()
                except:
                    pass

        print("视频音频合并完成")

    except Exception as e:
        print(f"合并音频视频文件时出错: {e}")


# 可选：添加一个更精确的调整版本
def adjust_video_to_audio_duration(video_clip, audio_duration, method='speed'):
    """
    调整视频时长以匹配音频时长

    参数:
        video_clip: 原始视频剪辑
        audio_duration: 目标音频时长
        method: 调整方法
            - 'speed': 调整播放速度（默认）
            - 'cut': 裁剪视频
            - 'loop': 循环视频
            - 'freeze': 冻结最后一帧
    """
    video_duration = video_clip.duration

    if abs(video_duration - audio_duration) < 0.1:
        return video_clip  # 时长接近，无需调整

    if method == 'speed':
        # 调整播放速度
        speed_factor = video_duration / audio_duration
        return video_clip.fx(vfx.speedx, speed_factor)

    elif method == 'cut':
        # 裁剪视频
        if video_duration > audio_duration:
            return video_clip.subclip(0, audio_duration)
        else:
            # 视频太短，需要延长
            return extend_video_duration(video_clip, audio_duration)

    elif method == 'loop':
        # 循环视频直到达到目标时长
        from moviepy.editor import concatenate_videoclips
        loops_needed = int(audio_duration // video_duration) + 1
        clips = [video_clip] * loops_needed
        looped = concatenate_videoclips(clips)
        return looped.subclip(0, audio_duration)

    else:
        raise ValueError(f"未知的调整方法: {method}")


def extend_video_duration(video_clip, target_duration, method='freeze'):
    """
    延长视频时长

    参数:
        video_clip: 视频剪辑
        target_duration: 目标时长
        method: 延长方法
            - 'freeze': 冻结最后一帧
            - 'black': 添加黑帧
    """
    if video_clip.duration >= target_duration:
        return video_clip

    if method == 'freeze':
        # 冻结最后一帧
        last_frame = video_clip.to_ImageClip(t=video_clip.duration - 0.1)
        last_frame = last_frame.set_duration(target_duration - video_clip.duration)
        from moviepy.editor import concatenate_videoclips
        return concatenate_videoclips([video_clip, last_frame])

    elif method == 'black':
        # 添加黑帧
        from moviepy.editor import ColorClip
        black_screen = ColorClip(
            size=video_clip.size,
            color=(0, 0, 0),
            duration=target_duration - video_clip.duration
        )
        black_screen = black_screen.set_fps(video_clip.fps)
        from moviepy.editor import concatenate_videoclips
        return concatenate_videoclips([video_clip, black_screen])


# 基本使用
mergeMP4andAudio(".\\runs\\detect\\exp\\a.mp4", ".\\runs\\detect\\exp\\a.wav", "output.mp4")

# 如果需要不同的调整策略
video_clip = VideoFileClip(".\\detect\\exp\\video.mp4")
audio_clip = AudioFileClip(".\\detect\\exp\\audio.wav")
adjusted_video = adjust_video_to_audio_duration(
    video_clip,
    audio_clip.duration,
    method='cut'  # 或 'speed', 'loop'
)
'''
选择哪种调整方法取决于您的具体需求：

speed：适合内容连续的场景，但会改变播放速度

cut：适合可以裁剪的内容

loop：适合循环播放的背景视频
'''