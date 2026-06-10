mono.py — MuMu / 模拟器 自动化说明

目的
- 在电脑上对运行在模拟器内的游戏进行模板匹配并自动点击。
- 支持两种点击模式：直接通过 ADB 点击（推荐；稳定），或在宿主机上映射窗口并用鼠标点击（不如 ADB 稳定，但可用作备用）。

安装依赖

在 Windows 上（建议创建虚拟环境）：

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

如果只使用 ADB 模式，只需安装 `opencv-python` 和 `numpy`：

```powershell
pip install opencv-python numpy
```

运行示例

- ADB 模式（推荐）

```powershell
python mono.py templates/ready.jpg --mode adb
```

- GUI 模式（宿主点击，需要窗口标题来定位）：

```powershell
python mono.py templates/ready.jpg --mode gui --window-title MuMu --loop
```

参数说明
- `template`: 模板图片路径（相对于工作目录）
- `--mode`: `adb` 或 `gui`
- `--threshold`: 匹配阈值，0..1，默认 0.86
- `--region x1 y1 x2 y2`: 可选，用 0..1 的比例指定识别区域
- `--loop`: 循环运行直到 Ctrl-C
- `--debug-dir`: 保存匹配与点击附近截图的目录

注意事项
- 推荐使用 ADB：在任何缩放或窗口非活动情况下都能可靠点击。
- GUI 模式仍然依赖 ADB 抓屏来获得设备像素分辨率；然后把设备坐标映射到宿主窗口坐标并用鼠标点击。窗口必须可见且位置/缩放稳定。
- 如果使用 MuMu，确定模拟器已启用 ADB（通常在设置或工具栏可开启），并通过 `adb devices` 能看到设备。

后续我可以帮你：
- 把脚本自动检测 MuMu 的 adb 端口并连接
- 添加可配置的点击偏移、短按/长按选项
- 把调试输出整理成日志文件
