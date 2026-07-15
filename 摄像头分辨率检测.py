# import cv2 as cv
# def check_camera_supported_resolutions(camera_id=0):
#     """检查摄像头支持的分辨率"""
#     cap = cv.VideoCapture(camera_id)
#
#     # 常见分辨率列表
#     resolutions = [
#         (1920, 1080),
#         (1280, 720),
#         (800, 600),
#         (640, 480),
#         (320, 240)
#     ]
#
#     supported = []
#     for width, height in resolutions:
#         cap.set(cv.CAP_PROP_FRAME_WIDTH, width)
#         cap.set(cv.CAP_PROP_FRAME_HEIGHT, height)
#
#         actual_width = int(cap.get(cv.CAP_PROP_FRAME_WIDTH))
#         actual_height = int(cap.get(cv.CAP_PROP_FRAME_HEIGHT))
#         cv.CAP_PROP_FPS
#         cv.CAP_PROP_FPS
#         if actual_width == width and actual_height == height:
#             supported.append((width, height))
#             print(f"✓ 支持 {width}x{height}")
#         else:
#             print(f"✗ 不支持 {width}x{height} (实际: {actual_width}x{actual_height})")
#
#     cap.release()
#     return supported
#
#
# # 使用示例
# supported_res = check_camera_supported_resolutions(0)
# print(f"\n摄像头支持的完整分辨率: {supported_res}")
import cv2 as cv


def check_camera_fps_capabilities(camera_id=0, fps_list=None):
    """
    测试摄像头在不同分辨率下支持设置的FPS范围

    参数:
        camera_id: 摄像头ID (默认0)
        fps_list: 要测试的FPS列表 (默认常用FPS值)

    返回:
        dict: 包含每个分辨率下支持FPS的字典
    """
    if fps_list is None:
        fps_list = [10, 15, 20, 25, 30, 60, 90, 120]

    cap = cv.VideoCapture(camera_id)

    if not cap.isOpened():
        print(f"错误: 无法打开摄像头 {camera_id}")
        return {}

    # 常见分辨率列表
    resolutions = [
        (1920, 1080),  # 1080p
        (1280, 720),  # 720p
        (1024, 768),  # XGA
        (800, 600),  # SVGA
        (640, 480),  # VGA
        (320, 240),  # QVGA
    ]

    results = {}

    print(f"摄像头 {camera_id} FPS支持测试")
    print("=" * 60)

    for width, height in resolutions:
        # 尝试设置分辨率
        cap.set(cv.CAP_PROP_FRAME_WIDTH, width)
        cap.set(cv.CAP_PROP_FRAME_HEIGHT, height)

        # 获取实际设置的分辨率
        actual_width = int(cap.get(cv.CAP_PROP_FRAME_WIDTH))
        actual_height = int(cap.get(cv.CAP_PROP_FRAME_HEIGHT))

        if actual_width == width and actual_height == height:
            print(f"\n分辨率 {width}x{height}:")
            print("-" * 30)

            supported_fps = []

            for fps in fps_list:
                # 尝试设置FPS
                cap.set(cv.CAP_PROP_FPS, fps)

                # 获取实际设置的FPS
                actual_fps = cap.get(cv.CAP_PROP_FPS)

                # 判断是否设置成功
                if actual_fps > 0:
                    # 允许一定的误差范围 (±1 fps)
                    if abs(actual_fps - fps) <= 1:
                        status = "✓"
                        supported_fps.append(fps)
                    else:
                        status = f"≈ (实际: {actual_fps:.1f})"
                    print(f"  {status} 可设置FPS: {fps}")
                else:
                    print(f"  ✗ 无法设置FPS: {fps}")

            results[(width, height)] = supported_fps

            # 显示摄像头默认FPS
            default_fps = cap.get(cv.CAP_PROP_FPS)
            if default_fps > 0:
                print(f"  默认FPS: {default_fps:.1f}")

    cap.release()

    # 显示摘要信息
    print("\n" + "=" * 60)
    print("FPS支持情况摘要:")
    print("=" * 60)

    for (width, height), fps_values in results.items():
        if fps_values:
            print(f"{width}x{height}: 支持FPS {sorted(fps_values)}")

    return results


def get_camera_default_fps_range(camera_id=0):
    """
    获取摄像头在不同分辨率下的默认FPS范围
    """
    cap = cv.VideoCapture(camera_id)

    if not cap.isOpened():
        print(f"错误: 无法打开摄像头 {camera_id}")
        return None

    resolutions = [
        (640, 480),
        (800, 600),
        (1024, 768),
        (1280, 720),
        (1920, 1080),
    ]

    print(f"摄像头 {camera_id} 默认FPS测试")
    print("=" * 50)

    fps_results = {}

    for width, height in resolutions:
        # 设置分辨率
        cap.set(cv.CAP_PROP_FRAME_WIDTH, width)
        cap.set(cv.CAP_PROP_FRAME_HEIGHT, height)

        actual_width = int(cap.get(cv.CAP_PROP_FRAME_WIDTH))
        actual_height = int(cap.get(cv.CAP_PROP_FRAME_HEIGHT))

        if actual_width == width and actual_height == height:
            # 读取FPS值
            fps = cap.get(cv.CAP_PROP_FPS)
            if fps > 0:
                fps_results[(width, height)] = fps
                print(f"{width}x{height}: 默认FPS = {fps:.1f}")
            else:
                print(f"{width}x{height}: 无法获取FPS")
        else:
            print(f"{width}x{height}: 不支持该分辨率")

    cap.release()
    return fps_results


def test_fps_stability(camera_id=0, width=640, height=480, target_fps=30, duration=5):
    """
    测试特定分辨率下FPS的稳定性

    参数:
        camera_id: 摄像头ID
        width, height: 分辨率
        target_fps: 目标FPS
        duration: 测试时长(秒)
    """
    cap = cv.VideoCapture(camera_id)

    if not cap.isOpened():
        print(f"错误: 无法打开摄像头 {camera_id}")
        return

    # 设置分辨率
    cap.set(cv.CAP_PROP_FRAME_WIDTH, width)
    cap.set(cv.CAP_PROP_FRAME_HEIGHT, height)

    # 设置目标FPS
    cap.set(cv.CAP_PROP_FPS, target_fps)

    # 获取实际设置值
    actual_width = int(cap.get(cv.CAP_PROP_FRAME_WIDTH))
    actual_height = int(cap.get(cv.CAP_PROP_FRAME_HEIGHT))
    actual_fps = cap.get(cv.CAP_PROP_FPS)

    print(f"测试设置: {actual_width}x{actual_height}, 目标FPS: {target_fps}")
    print(f"实际FPS设置: {actual_fps:.1f}")
    print(f"测试时长: {duration}秒")
    print("-" * 50)

    # 测试实际帧率
    import time

    frame_count = 0
    start_time = time.time()

    print("正在测试FPS稳定性... (按'q'退出)")

    while time.time() - start_time < duration:
        ret, frame = cap.read()
        if not ret:
            print("读取帧失败")
            break

        frame_count += 1

        # 显示帧率信息
        elapsed_time = time.time() - start_time
        current_fps = frame_count / elapsed_time if elapsed_time > 0 else 0

        # 在图像上显示信息
        cv.putText(frame, f"FPS: {current_fps:.1f}", (10, 30),
                   cv.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)
        cv.putText(frame, f"Target: {target_fps}", (10, 70),
                   cv.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)
        cv.putText(frame, f"Resolution: {actual_width}x{actual_height}", (10, 110),
                   cv.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)

        cv.imshow('FPS Test', frame)

        if cv.waitKey(1) & 0xFF == ord('q'):
            break

    end_time = time.time()
    total_time = end_time - start_time
    measured_fps = frame_count / total_time if total_time > 0 else 0

    print("\n测试结果:")
    print(f"总帧数: {frame_count}")
    print(f"总时间: {total_time:.2f}秒")
    print(f"实测FPS: {measured_fps:.1f}")
    print(f"设置FPS: {actual_fps:.1f}")
    print(f"误差: {abs(measured_fps - actual_fps):.1f} FPS")

    cap.release()
    cv.destroyAllWindows()

    return measured_fps


def find_optimal_fps_settings(camera_id=0):
    """
    寻找最佳FPS设置组合
    """
    print("正在寻找最佳FPS设置...")
    print("=" * 50)

    # 先获取支持的分辨率
    resolutions = check_camera_fps_capabilities(camera_id)

    if not resolutions:
        print("未找到支持的分辨率")
        return

    # 分析结果
    best_settings = []

    for (width, height), fps_list in resolutions.items():
        if fps_list:
            max_fps = max(fps_list)
            min_fps = min(fps_list)
            fps_count = len(fps_list)

            print(f"\n{width}x{height}:")
            print(f"  支持FPS范围: {min_fps}-{max_fps}")
            print(f"  支持FPS数量: {fps_count}个")

            # 推荐设置
            if 30 in fps_list:
                recommended_fps = 30
            elif 25 in fps_list:
                recommended_fps = 25
            elif 60 in fps_list:
                recommended_fps = 60
            else:
                recommended_fps = max_fps

            best_settings.append({
                'resolution': (width, height),
                'max_fps': max_fps,
                'recommended_fps': recommended_fps,
                'supported_fps': fps_list
            })

    # 按推荐优先级排序
    if best_settings:
        print("\n" + "=" * 50)
        print("推荐设置 (按优先级排序):")

        # 优先级: 1080p@30fps > 720p@30fps > 最高FPS > 其他
        priority_order = []

        # 查找1080p@30fps
        for setting in best_settings:
            if setting['resolution'] == (1920, 1080) and 30 in setting['supported_fps']:
                priority_order.append(setting)
                print(f"1. 1080p@30fps: {setting['resolution'][0]}x{setting['resolution'][1]} @ 30 FPS")
                break

        # 查找720p@30fps
        for setting in best_settings:
            if setting['resolution'] == (1280, 720) and 30 in setting['supported_fps']:
                if setting not in priority_order:
                    priority_order.append(setting)
                    print(f"2. 720p@30fps: {setting['resolution'][0]}x{setting['resolution'][1]} @ 30 FPS")
                break

        # 查找最高FPS
        max_fps_setting = max(best_settings, key=lambda x: x['max_fps'])
        if max_fps_setting not in priority_order:
            priority_order.append(max_fps_setting)
            print(
                f"3. 最高FPS: {max_fps_setting['resolution'][0]}x{max_fps_setting['resolution'][1]} @ {max_fps_setting['max_fps']} FPS")

        # 其他设置
        for setting in best_settings:
            if setting not in priority_order:
                priority_order.append(setting)
                print(
                    f"4. 其他: {setting['resolution'][0]}x{setting['resolution'][1]} @ {setting['recommended_fps']} FPS")

    return best_settings


# 使用示例
if __name__ == "__main__":
    print("摄像头FPS检测工具")
    print("=" * 50)

    # 测试摄像头0
    camera_id = 0

    # 1. 获取默认FPS
    print("\n1. 获取摄像头默认FPS设置:")
    default_fps = get_camera_default_fps_range(camera_id)

    # 2. 测试FPS支持情况
    print("\n2. 测试FPS支持情况:")
    fps_capabilities = check_camera_fps_capabilities(
        camera_id=camera_id,
        fps_list=[10, 15, 20, 25, 30, 60]  # 可以自定义要测试的FPS
    )

    # 3. 寻找最佳设置
    print("\n3. 分析最佳FPS设置:")
    optimal_settings = find_optimal_fps_settings(camera_id)

    # 4. 测试特定设置的稳定性
    if optimal_settings and len(optimal_settings) > 0:
        print("\n4. 测试推荐设置的稳定性:")
        best_setting = optimal_settings[0]
        width, height = best_setting['resolution']
        recommended_fps = best_setting['recommended_fps']

        print(f"将测试: {width}x{height} @ {recommended_fps} FPS")
        response = input("是否开始稳定性测试? (y/n): ")

        if response.lower() == 'y':
            test_fps_stability(
                camera_id=camera_id,
                width=width,
                height=height,
                target_fps=recommended_fps,
                duration=10
            )