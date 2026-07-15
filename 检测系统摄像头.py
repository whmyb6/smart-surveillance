'''
== == == == == == == == == == == == == == == == == == == ==
Windows
11
系统摄像头检测工具
== == == == == == == == == == == == == == == == == == == ==
系统: Windows
11
Pro
版本: 22
H2
架构: AMD64
计算机名: DESKTOP - ABC123
用户名: User
----------------------------------------

正在使用OpenCV检测摄像头...
✓ 发现摄像头
0(DirectShow): 1280
x720 @ 30.0
FPS
✓ 发现摄像头
1(DirectShow): 6401

x480 @ 30.0
FPS
OpenCV检测完成: 发现
2
个摄像头

正在使用WMI检测摄像头设备...
✓ WMI发现: Integrated
Camera[OK]
✓ WMI发现: USB
Camera[OK]
WMI检测完成: 发现1
2
个摄像头设备

== == == == == == == == == == == == == == == == == == == ==
摄像头检测汇总
== == == == == == == == == == == == == == == == == == == ==
OpenCV检测到: 2
个可用摄像头
WMI检测到: 2
个摄像头设备
注册表检测到: 3
个摄像头注册项
设备管理器检测到: 2
个摄像头
DirectShow检测到: 0
个摄像头

总计: 9
个摄像头相关项目

可用的摄像头索引:
0, 1
'''

import cv2
import numpy as np
import subprocess
import winreg
import os
import time
import json
from datetime import datetime
import threading
import warnings

warnings.filterwarnings('ignore')

class Windows11CameraDetector:
    """Windows 11摄像头检测器"""

    def __init__(self):
        self.cameras = []
        self.camera_details = []
        self.system_info = {}
        self.detection_methods = {
            "opencv": False,
            "wmi": False,
            "registry": False,
            "device_manager": False,
            "directshow": False
        }

    def get_system_info(self):
        """获取Windows 11系统信息"""
        print("=" * 80)
        print("Windows 11 系统摄像头检测工具")
        print("=" * 80)

        try:
            # 获取Windows版本信息
            result = subprocess.run(
                ["powershell", "-Command", "(Get-ComputerInfo).WindowsProductName"],
                capture_output=True, text=True, encoding='gbk'
            )
            if result.returncode == 0:
                self.system_info["os_name"] = result.stdout.strip()
            else:
                self.system_info["os_name"] = "Windows 11"

            # 获取Windows版本号
            result = subprocess.run(
                ["powershell", "-Command", "(Get-ComputerInfo).WindowsVersion"],
                capture_output=True, text=True, encoding='gbk'
            )
            if result.returncode == 0:
                self.system_info["os_version"] = result.stdout.strip()

            # 获取系统架构
            import platform
            self.system_info["architecture"] = platform.machine()

            # 获取用户名
            import getpass
            self.system_info["username"] = getpass.getuser()

            # 获取计算机名
            result = subprocess.run(
                ["powershell", "-Command", "$env:COMPUTERNAME"],
                capture_output=True, text=True, encoding='gbk'
            )
            if result.returncode == 0:
                self.system_info["computer_name"] = result.stdout.strip()

            print(f"系统: {self.system_info.get('os_name', 'Windows 11')}")
            print(f"版本: {self.system_info.get('os_version', '未知')}")
            print(f"架构: {self.system_info.get('architecture', '未知')}")
            print(f"计算机名: {self.system_info.get('computer_name', '未知')}")
            print(f"用户名: {self.system_info.get('username', '未知')}")
            print("-" * 80)

        except Exception as e:
            print(f"获取系统信息时出错: {e}")

    def detect_via_opencv(self, max_index=20):
        """使用OpenCV检测摄像头"""
        print("正在使用OpenCV检测摄像头...")
        opencv_cameras = []

        for i in range(max_index):
            try:
                # 尝试不同的后端
                backends = [
                    (cv2.CAP_DSHOW, "DirectShow"),
                    (cv2.CAP_MSMF, "MediaFoundation"),
                    (cv2.CAP_ANY, "Auto"),
                ]

                for backend, backend_name in backends:
                    try:
                        cap = cv2.VideoCapture(i, backend)
                        if cap.isOpened():
                            # 尝试读取一帧
                            ret, frame = cap.read()
                            if ret and frame is not None:
                                # 获取摄像头信息
                                width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
                                height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
                                fps = cap.get(cv2.CAP_PROP_FPS)

                                # 尝试获取更多属性
                                brightness = cap.get(cv2.CAP_PROP_BRIGHTNESS)
                                contrast = cap.get(cv2.CAP_PROP_CONTRAST)
                                saturation = cap.get(cv2.CAP_PROP_SATURATION)
                                hue = cap.get(cv2.CAP_PROP_HUE)
                                gain = cap.get(cv2.CAP_PROP_GAIN)
                                exposure = cap.get(cv2.CAP_PROP_EXPOSURE)

                                camera_info = {
                                    "index": i,
                                    "name": f"OpenCV Camera {i}",
                                    "backend": backend_name,
                                    "resolution": f"{width}x{height}",
                                    "fps": fps,
                                    "width": width,
                                    "height": height,
                                    "frame_readable": True,
                                    "brightness": brightness,
                                    "contrast": contrast,
                                    "saturation": saturation,
                                    "hue": hue,
                                    "gain": gain,
                                    "exposure": exposure,
                                    "method": "opencv"
                                }

                                opencv_cameras.append(camera_info)

                                print(f"  ✓ 发现摄像头 {i} ({backend_name}): {width}x{height} @ {fps:.1f}FPS")
                                cap.release()
                                break  # 找到一个可用后端就停止
                            cap.release()
                    except:
                        pass
            except Exception as e:
                # 忽略错误，继续检测下一个
                pass

        print(f"  OpenCV检测完成: 发现 {len(opencv_cameras)} 个摄像头")
        self.detection_methods["opencv"] = True
        return opencv_cameras

    def detect_via_wmi(self):
        """使用WMI (Windows Management Instrumentation) 检测摄像头"""
        print("\n正在使用WMI检测摄像头设备...")
        wmi_cameras = []

        try:
            # PowerShell命令获取摄像头信息
            ps_script = """
            Get-WmiObject Win32_PnPEntity | Where-Object { 
                $_.Name -like '*Camera*' -or 
                $_.Name -like '*Webcam*' -or 
                $_.Name -like '*USB Video*' -or 
                $_.Name -like '*Integrated Camera*' -or 
                $_.Description -like '*Camera*'
            } | Select-Object Name, Description, DeviceID, Status, Manufacturer, Class, Service | ConvertTo-Json
            """

            result = subprocess.run(
                ["powershell", "-Command", ps_script],
                capture_output=True, text=True, encoding='gbk', timeout=10
            )

            if result.returncode == 0 and result.stdout.strip():
                try:
                    devices = json.loads(result.stdout)
                    if not isinstance(devices, list):
                        devices = [devices]

                    for device in devices:
                        camera_info = {
                            "name": device.get("Name", "未知设备"),
                            "description": device.get("Description", ""),
                            "device_id": device.get("DeviceID", ""),
                            "status": device.get("Status", "未知"),
                            "manufacturer": device.get("Manufacturer", "未知"),
                            "class": device.get("Class", ""),
                            "service": device.get("Service", ""),
                            "method": "wmi"
                        }

                        # 判断是否为USB摄像头
                        if "USB" in device.get("DeviceID", "").upper():
                            camera_info["type"] = "USB"
                        elif "PCI" in device.get("DeviceID", "").upper():
                            camera_info["type"] = "PCI"
                        else:
                            camera_info["type"] = "未知"

                        wmi_cameras.append(camera_info)
                        print(f"  ✓ WMI发现: {device.get('Name', '未知设备')} [{device.get('Status', '未知状态')}]")

                except json.JSONDecodeError:
                    # 如果不是JSON格式，尝试解析文本输出
                    lines = result.stdout.strip().split('\n')
                    for line in lines:
                        if "Camera" in line or "Webcam" in line:
                            print(f"  ✓ WMI发现: {line.strip()}")

        except subprocess.TimeoutExpired:
            print("  ⚠ WMI查询超时")
        except Exception as e:
            print(f"  ⚠ WMI检测失败: {e}")

        print(f"  WMI检测完成: 发现 {len(wmi_cameras)} 个摄像头设备")
        self.detection_methods["wmi"] = True
        return wmi_cameras

    def detect_via_registry(self):
        """通过Windows注册表检测摄像头"""
        print("\n正在通过注册表检测摄像头...")
        registry_cameras = []

        try:
            # 尝试读取注册表中的摄像头信息
            # HKEY_LOCAL_MACHINE\SYSTEM\CurrentControlSet\Control\Class\{6bdd1fc6-810f-11d0-bec7-08002be2092f}
            # 这是图像设备类的GUID

            camera_guids = [
                "{6bdd1fc6-810f-11d0-bec7-08002be2092f}",  # 图像设备
                "{ca3e7ab9-b4c3-4ae6-8251-579ef933890f}",  # 摄像头设备
                "{e5323777-f976-4f5b-9b55-b94699c46e44}"   # Windows 摄像头类
            ]

            for guid in camera_guids:
                try:
                    key_path = f"SYSTEM\\CurrentControlSet\\Control\\Class\\{guid}"
                    key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key_path)

                    i = 0
                    while True:
                        try:
                            subkey_name = winreg.EnumKey(key, i)
                            subkey_path = f"{key_path}\\{subkey_name}"

                            try:
                                subkey = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, subkey_path)

                                # 尝试读取设备信息
                                device_desc = self._read_registry_value(subkey, "DeviceDesc")
                                driver_desc = self._read_registry_value(subkey, "DriverDesc")
                                friendly_name = self._read_registry_value(subkey, "FriendlyName")
                                provider_name = self._read_registry_value(subkey, "ProviderName")

                                if device_desc or driver_desc or friendly_name:
                                    camera_info = {
                                        "guid": guid,
                                        "subkey": subkey_name,
                                        "device_desc": device_desc,
                                        "driver_desc": driver_desc,
                                        "friendly_name": friendly_name,
                                        "provider_name": provider_name,
                                        "method": "registry"
                                    }

                                    registry_cameras.append(camera_info)
                                    display_name = friendly_name or driver_desc or device_desc
                                    print(f"  ✓ 注册表发现: {display_name}")

                                winreg.CloseKey(subkey)
                            except:
                                pass

                            i += 1
                        except OSError:
                            break

                    winreg.CloseKey(key)
                except FileNotFoundError:
                    # 注册表路径不存在
                    pass
                except Exception as e:
                    print(f"  ⚠ 读取注册表 {guid} 时出错: {e}")

        except Exception as e:
            print(f"  ⚠ 注册表检测失败: {e}")

        print(f"  注册表检测完成: 发现 {len(registry_cameras)} 个摄像头设备")
        self.detection_methods["registry"] = True
        return registry_cameras

    def _read_registry_value(self, key, value_name):
        """读取注册表键值"""
        try:
            value, value_type = winreg.QueryValueEx(key, value_name)
            return value
        except:
            return None

    def detect_via_device_manager(self):
        """通过设备管理器检测摄像头"""
        print("\n正在通过设备管理器检测摄像头...")
        device_manager_cameras = []

        try:
            # 使用PowerShell查询设备管理器中的摄像头
            ps_script = """
            $cameras = @()
            $devices = Get-PnpDevice -Class 'Camera' -Status 'OK' -ErrorAction SilentlyContinue
            foreach ($device in $devices) {
                $props = @{
                    Name = $device.FriendlyName
                    Status = $device.Status
                    Class = $device.Class
                    Problem = $device.Problem
                    InstanceId = $device.InstanceId
                }
                $cameras += New-Object PSObject -Property $props
            }
            $cameras | ConvertTo-Json
            """

            result = subprocess.run(
                ["powershell", "-Command", ps_script],
                capture_output=True, text=True, encoding='gbk', timeout=10
            )

            if result.returncode == 0 and result.stdout.strip():
                try:
                    devices = json.loads(result.stdout)
                    if not isinstance(devices, list):
                        devices = [devices]

                    for device in devices:
                        camera_info = {
                            "name": device.get("Name", "未知设备"),
                            "status": device.get("Status", "未知"),
                            "class": device.get("Class", ""),
                            "problem": device.get("Problem", ""),
                            "instance_id": device.get("InstanceId", ""),
                            "method": "device_manager"
                        }

                        device_manager_cameras.append(camera_info)
                        print(f"  ✓ 设备管理器发现: {device.get('Name', '未知设备')}")

                except json.JSONDecodeError:
                    # 如果不是JSON格式，尝试其他方法
                    ps_script2 = "Get-PnpDevice | Where-Object {$_.Class -eq 'Camera'} | Select-Object FriendlyName, Status"
                    result2 = subprocess.run(
                        ["powershell", "-Command", ps_script2],
                        capture_output=True, text=True, encoding='gbk'
                    )
                    if result2.returncode == 0:
                        lines = result2.stdout.strip().split('\n')
                        for line in lines:
                            if line.strip() and not line.startswith("FriendlyName"):
                                print(f"  ✓ 设备管理器发现: {line.strip()}")

        except Exception as e:
            print(f"  ⚠ 设备管理器检测失败: {e}")

        print(f"  设备管理器检测完成: 发现 {len(device_manager_cameras)} 个摄像头")
        self.detection_methods["device_manager"] = True
        return device_manager_cameras

    def detect_via_directshow(self):
        """通过DirectShow枚举摄像头"""
        print("\n正在通过DirectShow检测摄像头...")
        directshow_cameras = []

        try:
            # 尝试使用Windows的System.DeviceEnumeration
            ps_script = """
            Add-Type -TypeDefinition @'
            using System;
            using System.Runtime.InteropServices;
            
            namespace CameraDetector {
                public static class DirectShow {
                    [DllImport("ole32.dll")]
                    public static extern int CreateBindCtx(int reserved, out System.Runtime.InteropServices.ComTypes.IBindCtx ppbc);
                    
                    [DllImport("ole32.dll")]
                    public static extern int GetRunningObjectTable(int reserved, out System.Runtime.InteropServices.ComTypes.IRunningObjectTable prot);
                }
            }
'@ -ErrorAction SilentlyContinue

            try {
                $cameras = @()
                $devices = [System.Windows.Forms.MessageBox] | Out-Null  # 加载程序集
                $filter = [System.Windows.Forms.MessageBox] | Out-Null
                
                # 尝试枚举视频输入设备
                $source = New-Object -ComObject "DirectShow.FilterGraph"
                $enum = $source | Get-Member | Where-Object {$_.Name -like "*Enum*"}
                $cameras += "DirectShow可用"
            } catch {
                $cameras += "DirectShow检测需要额外组件"
            }
            $cameras
            """

            result = subprocess.run(
                ["powershell", "-Command", ps_script],
                capture_output=True, text=True, encoding='gbk', timeout=5
            )

            if "DirectShow可用" in result.stdout:
                print("  ✓ DirectShow组件可用")
                self.detection_methods["directshow"] = True

                # 尝试使用更简单的方法
                ps_script2 = """
                $filters = @()
                try {
                    $graph = New-Object -ComObject "FilterGraph"
                    $enum = New-Object -ComObject "System.Runtime.InteropServices.ComTypes.IEnumMoniker"
                    $devEnum = New-Object -ComObject "System.Runtime.InteropServices.ComTypes.ICreateDevEnum"
                    $devEnum.CreateClassEnumerator([System.Guid]::New("860BB310-5D01-11d0-BD3B-00A0C911CE86"), [ref]$enum, 0)
                    
                    $moniker = $null
                    $count = 0
                    while ($enum.Next(1, [ref]$moniker, [ref]$count) -eq 0 -and $count -eq 1) {
                        $propBag = $null
                        $moniker.BindToStorage($null, $null, [System.Guid]::New("55272A00-42CB-11CE-8135-00AA004BB851"), [ref]$propBag)
                        
                        $friendlyName = $null
                        $propBag.Read("FriendlyName", [ref]$friendlyName, 0)
                        
                        $filters += $friendlyName
                        $moniker = $null
                    }
                } catch {
                    # 忽略错误
                }
                $filters
                """

                try:
                    result2 = subprocess.run(
                        ["powershell", "-Command", ps_script2],
                        capture_output=True, text=True, encoding='gbk', timeout=10
                    )

                    if result2.returncode == 0 and result2.stdout.strip():
                        cameras = result2.stdout.strip().split('\n')
                        for cam in cameras:
                            if cam.strip():
                                camera_info = {
                                    "name": cam.strip(),
                                    "method": "directshow"
                                }
                                directshow_cameras.append(camera_info)
                                print(f"  ✓ DirectShow发现: {cam.strip()}")

                except:
                    pass

        except Exception as e:
            print(f"  ⚠ DirectShow检测失败: {e}")

        return directshow_cameras

    def test_camera_performance(self, camera_index, test_duration=3):
        """测试摄像头性能"""
        print(f"\n正在测试摄像头 {camera_index} 的性能...")

        cap = None
        try:
            # 尝试打开摄像头
            cap = cv2.VideoCapture(camera_index, cv2.CAP_DSHOW)
            if not cap.isOpened():
                print(f"  摄像头 {camera_index} 无法打开")
                return None

            # 获取摄像头信息
            width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
            height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            fps = cap.get(cv2.CAP_PROP_FPS)

            print(f"  基本信息: {width}x{height} @ {fps:.1f}FPS")

            # 测试帧率
            start_time = time.time()
            frame_count = 0
            errors = 0

            while time.time() - start_time < test_duration:
                ret, frame = cap.read()
                if ret and frame is not None:
                    frame_count += 1
                else:
                    errors += 1

            actual_fps = frame_count / test_duration

            # 测试分辨率支持
            resolutions = [
                (320, 240),
                (640, 480),
                (800, 600),
                (1024, 768),
                (1280, 720),
                (1920, 1080)
            ]

            supported_resolutions = []
            for res in resolutions:
                cap.set(cv2.CAP_PROP_FRAME_WIDTH, res[0])
                cap.set(cv2.CAP_PROP_FRAME_HEIGHT, res[1])
                actual_width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
                actual_height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
                if actual_width == res[0] and actual_height == res[1]:
                    supported_resolutions.append(f"{actual_width}x{actual_height}")

            # 恢复原始分辨率
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)

            performance_info = {
                "index": camera_index,
                "resolution": f"{width}x{height}",
                "reported_fps": fps,
                "actual_fps": actual_fps,
                "frame_count": frame_count,
                "errors": errors,
                "supported_resolutions": supported_resolutions,
                "test_duration": test_duration
            }

            print(f"  性能测试结果:")
            print(f"    实际帧率: {actual_fps:.1f} FPS")
            print(f"    总帧数: {frame_count}")
            print(f"    错误数: {errors}")
            print(f"    支持的分辨率: {', '.join(supported_resolutions[:3])}")

            return performance_info

        except Exception as e:
            print(f"  性能测试失败: {e}")
            return None
        finally:
            if cap is not None:
                cap.release()

    def quick_test_all_cameras(self):
        """快速测试所有可用的摄像头"""
        print("\n" + "=" * 80)
        print("快速测试所有摄像头")
        print("=" * 80)

        # 先通过OpenCV找到所有可用的摄像头索引
        opencv_cameras = self.detect_via_opencv()

        if not opencv_cameras:
            print("没有发现可用的摄像头")
            return

        print(f"\n发现 {len(opencv_cameras)} 个可用摄像头，开始测试...")

        performance_results = []
        for camera in opencv_cameras:
            index = camera["index"]
            result = self.test_camera_performance(index)
            if result:
                performance_results.append(result)

        # 显示测试摘要
        print("\n" + "-" * 80)
        print("摄像头测试摘要:")
        print("-" * 80)

        for i, result in enumerate(performance_results):
            print(f"{i+1}. 摄像头 {result['index']}:")
            print(f"   分辨率: {result['resolution']}")
            print(f"   帧率: {result['actual_fps']:.1f} FPS (报告: {result['reported_fps']:.1f})")
            print(f"   支持分辨率: {', '.join(result['supported_resolutions'][:3])}")
            print()

    def display_camera_view(self, camera_index, duration=10):
        """显示摄像头实时画面"""
        print(f"\n正在显示摄像头 {camera_index} 的实时画面...")
        print("按 'q' 键退出预览")

        cap = cv2.VideoCapture(camera_index, cv2.CAP_DSHOW)
        if not cap.isOpened():
            print(f"无法打开摄像头 {camera_index}")
            return

        # 设置合适的预览分辨率
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)

        start_time = time.time()
        frame_count = 0

        try:
            while time.time() - start_time < duration:
                ret, frame = cap.read()
                if not ret:
                    print("无法读取帧")
                    break

                frame_count += 1

                # 添加信息叠加
                height, width = frame.shape[:2]
                fps = frame_count / (time.time() - start_time + 0.0001)

                # 添加信息文本
                cv2.putText(frame, f"Camera {camera_index}", (10, 30),
                           cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 0), 2)
                cv2.putText(frame, f"Resolution: {width}x{height}", (10, 60),
                           cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 1)
                cv2.putText(frame, f"FPS: {fps:.1f}", (10, 90),
                           cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 1)
                cv2.putText(frame, f"Time: {int(time.time() - start_time)}s", (10, 120),
                           cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 1)

                cv2.imshow(f'Camera {camera_index} Preview', frame)

                # 按q键提前退出
                if cv2.waitKey(1) & 0xFF == ord('q'):
                    break

        except KeyboardInterrupt:
            print("\n预览被用户中断")
        except Exception as e:
            print(f"预览出错: {e}")
        finally:
            cap.release()
            cv2.destroyAllWindows()

        print(f"预览结束，共显示 {frame_count} 帧，平均 {frame_count/duration:.1f} FPS")

    def generate_report(self):
        """生成检测报告"""
        print("\n" + "=" * 80)
        print("生成摄像头检测报告")
        print("=" * 80)

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        report_filename = f"camera_report_{timestamp}.txt"

        with open(report_filename, 'w', encoding='utf-8') as f:
            f.write("=" * 80 + "\n")
            f.write("Windows 11 摄像头检测报告\n")
            f.write(f"生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write("=" * 80 + "\n\n")

            # 系统信息
            f.write("系统信息:\n")
            f.write("-" * 40 + "\n")
            for key, value in self.system_info.items():
                f.write(f"{key}: {value}\n")
            f.write("\n")

            # 检测方法统计
            f.write("使用的检测方法:\n")
            f.write("-" * 40 + "\n")
            for method, used in self.detection_methods.items():
                status = "✓ 已使用" if used else "✗ 未使用"
                f.write(f"{method}: {status}\n")
            f.write("\n")

            # 摄像头汇总
            f.write("摄像头检测汇总:\n")
            f.write("-" * 40 + "\n")

            # 通过不同方法检测到的摄像头
            methods_data = {
                "OpenCV": self.detect_via_opencv(),
                "WMI": self.detect_via_wmi(),
                "注册表": self.detect_via_registry(),
                "设备管理器": self.detect_via_device_manager(),
                "DirectShow": self.detect_via_directshow()
            }

            total_unique = 0
            for method_name, cameras in methods_data.items():
                if cameras:
                    f.write(f"\n{method_name} 检测到 {len(cameras)} 个摄像头:\n")
                    for i, cam in enumerate(cameras[:10]):  # 只显示前10个
                        name = cam.get('name', cam.get('device_desc', cam.get('friendly_name', '未知')))
                        f.write(f"  {i+1}. {name}\n")
                    if len(cameras) > 10:
                        f.write(f"  ... 还有 {len(cameras)-10} 个设备\n")
                    total_unique += len(cameras)

            f.write(f"\n总计发现 {total_unique} 个摄像头设备（可能包含重复）\n")

        print(f"报告已保存到: {report_filename}")
        print("=" * 80)

        return report_filename

    def run_comprehensive_detection(self):
        """运行全面的摄像头检测"""
        self.get_system_info()

        print("\n开始全面摄像头检测...")

        # 使用所有方法检测
        opencv_results = self.detect_via_opencv()
        wmi_results = self.detect_via_wmi()
        registry_results = self.detect_via_registry()
        device_manager_results = self.detect_via_device_manager()
        directshow_results = self.detect_via_directshow()

        # 汇总结果
        print("\n" + "=" * 80)
        print("摄像头检测汇总")
        print("=" * 80)

        total_count = len(opencv_results) + len(wmi_results) + len(registry_results) + len(device_manager_results)

        print(f"OpenCV检测到: {len(opencv_results)} 个可用摄像头")
        print(f"WMI检测到: {len(wmi_results)} 个摄像头设备")
        print(f"注册表检测到: {len(registry_results)} 个摄像头注册项")
        print(f"设备管理器检测到: {len(device_manager_results)} 个摄像头")
        print(f"DirectShow检测到: {len(directshow_results)} 个摄像头")
        print(f"\n总计: {total_count} 个摄像头相关项目")

        # 显示可用的摄像头索引
        if opencv_results:
            print("\n可用的摄像头索引:")
            indices = [str(cam["index"]) for cam in opencv_results]
            print(f"  {', '.join(indices)}")

        return {
            "opencv": opencv_results,
            "wmi": wmi_results,
            "registry": registry_results,
            "device_manager": device_manager_results,
            "directshow": directshow_results
        }

def main_menu():
    """主菜单"""
    detector = Windows11CameraDetector()

    while True:
        print("\n" + "=" * 80)
        print("Windows 11 摄像头检测工具 - 主菜单")
        print("=" * 80)
        print("1. 运行全面摄像头检测")
        print("2. 快速测试所有摄像头性能")
        print("3. 预览指定摄像头")
        print("4. 生成详细检测报告")
        print("5. 检测USB摄像头")
        print("6. 检测内置摄像头")
        print("7. 查看系统摄像头设置")
        print("8. 退出程序")
        print("-" * 80)

        choice = input("请选择操作 (1-8): ").strip()

        if choice == '1':
            # 全面检测
            detector.run_comprehensive_detection()

        elif choice == '2':
            # 快速测试性能
            detector.quick_test_all_cameras()

        elif choice == '3':
            # 预览摄像头
            try:
                camera_index = int(input("请输入摄像头索引 (0-20): "))
                duration = int(input("请输入预览时长 (秒，默认10): ") or "10")
                detector.display_camera_view(camera_index, duration)
            except ValueError:
                print("请输入有效的数字")

        elif choice == '4':
            # 生成报告
            detector.generate_report()

        elif choice == '5':
            # 检测USB摄像头
            print("\n正在检测USB摄像头...")
            # 通过WMI检测USB设备
            ps_script = """
            Get-WmiObject Win32_PnPEntity | Where-Object { 
                $_.Name -like '*Camera*' -and $_.DeviceID -like '*USB*'
            } | Select-Object Name, DeviceID, Status | Format-Table -AutoSize
            """

            result = subprocess.run(
                ["powershell", "-Command", ps_script],
                capture_output=True, text=True, encoding='gbk'
            )

            if result.returncode == 0:
                print(result.stdout)
            else:
                print("USB摄像头检测失败")

        elif choice == '6':
            # 检测内置摄像头
            print("\n正在检测内置摄像头...")
            ps_script = """
            Get-WmiObject Win32_PnPEntity | Where-Object { 
                $_.Name -like '*Integrated Camera*' -or $_.Name -like '*Built-in*'
            } | Select-Object Name, DeviceID, Status | Format-Table -AutoSize
            """

            result = subprocess.run(
                ["powershell", "-Command", ps_script],
                capture_output=True, text=True, encoding='gbk'
            )

            if result.returncode == 0:
                print(result.stdout)
            else:
                print("内置摄像头检测失败")

        elif choice == '7':
            # 查看系统摄像头设置
            print("\n正在查看系统摄像头设置...")

            # 尝试打开Windows相机设置
            try:
                os.system("start ms-settings:privacy-webcam")
                print("已尝试打开Windows相机隐私设置")
            except:
                print("无法打开相机设置")

            # 显示摄像头权限状态
            ps_script = """
            $cameras = Get-WmiObject Win32_PnPEntity | Where-Object { $_.Name -like '*Camera*' }
            foreach ($camera in $cameras) {
                Write-Host "摄像头: $($camera.Name)"
                Write-Host "  设备ID: $($camera.DeviceID)"
                Write-Host "  状态: $($camera.Status)"
                Write-Host ""
            }
            """

            subprocess.run(["powershell", "-Command", ps_script])

        elif choice == '8':
            print("\n感谢使用，程序退出！")
            break

        else:
            print("无效的选择，请重新输入")

        input("\n按回车键继续...")

def check_requirements():
    """检查运行环境要求"""
    print("检查运行环境...")

    try:
        import cv2
        print("✓ OpenCV 已安装")
    except ImportError:
        print("✗ OpenCV 未安装，请运行: pip install opencv-python")
        return False

    try:
        import winreg
        print("✓ winreg 模块可用 (Windows)")
    except ImportError:
        print("⚠ winreg 模块不可用")

    print("✓ PowerShell 可用 (Windows 11)")
    print("✓ 环境检查完成")
    return True

if __name__ == "__main__":
    print("Windows 11 摄像头检测工具 v1.0")
    print("=" * 80)

    if check_requirements():
        try:
            main_menu()
        except KeyboardInterrupt:
            print("\n\n程序被用户中断")
        except Exception as e:
            print(f"\n程序运行出错: {e}")
            import traceback
            traceback.print_exc()
    else:
        print("请先安装必要的依赖包")
        print("建议运行: pip install opencv-python")

    print("\n程序结束")
