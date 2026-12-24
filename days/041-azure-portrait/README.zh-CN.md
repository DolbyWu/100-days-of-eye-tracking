# Day 041 · Azure Portrait 蓝色人像

[在线体验](https://dolbywu.github.io/100-days-of-eye-tracking/days/041-azure-portrait/demo/) · [完整 4DV 素材](https://github.com/DolbyWu/100-days-of-eye-tracking/releases/tag/day-041-azure) · [English](README.md)

[![Play Azure Portrait](media/play.svg)](https://dolbywu.github.io/100-days-of-eye-tracking/days/041-azure-portrait/demo/)

[![凝视扫描](media/web.jpg)](https://dolbywu.github.io/100-days-of-eye-tracking/days/041-azure-portrait/demo/)

五秒的人像表演由随时间运动、显隐的高斯点组成。按空格暂停在一个表情上，再拖动观察不同角度。头部姿态和下颌轨迹驱动独立的解剖点云。蓝色头骨、金色大脑、青色眼球和暖色耳部都是艺术示意。

| 操作 | 效果 |
|---|---|
| 凝视 | 看向脸部，局部显现解剖结构。Unity 接入 Neon，网页用摄像头校准后估算视线。 |
| 左手 | 从握拳到张开，粒子从人像表面升起。移动手掌引导蓝色粒子，握拳聚合。 |
| 右手捏合 | 左右、上下移动控制旋转。靠近镜头放大，远离缩小。距离根据手掌在画面中的大小估算。松开保持，再捏合继续。 |
| 右手张开 | 手腕每转约 15° 切换一个视图，可反向切换。 |

![蓝色消散](media/lift.jpg)

## 网页版

推荐开启硬件加速的 Chrome。鼠标悬停扫描，拖动旋转，滚轮缩放，Disperse 控制消散。时间轴可拖动，R 重置。按 1–7 切换自然色、透明度、深度、法线、点云、运动和轮廓。点击 Enable camera 后跟随校准点，也可以跳过凝视只用双手。MediaPipe 依赖从网络加载，摄像头画面在本机处理。

![视图](media/Portrait-modes.jpg)

## Apple 芯片 Mac 上运行 Unity

安装 Xcode 命令行工具和 Unity Hub 默认路径下的 6000.3.23f1。在本目录执行以下命令，自动下载校验原件、编译手势插件、构建并测试。

```sh
./azure.sh
open Build/Azure.app
```

允许摄像头访问。使用 Neon 时将手机和 Mac 接入同一网络，另开终端在本目录运行以下命令。桥接使用 UDP 9039，可在最后一行追加 `--device 手机IP`。

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r Neon/requirements-mapping.txt
./start-neon.sh
```

![Unity 效果](media/Azure-preview.jpg)

原始 4DV 示例保留原权利，运行 [fetch-asset.sh](fetch-asset.sh) 可单独恢复到 Assets/StreamingAssets。网页每三个高斯点保留一个，运行 `python3 pack_web.py` 可重新生成。解剖点云、头部及下颌轨迹、标记和着色器见 [Assets/Resources](Assets/Resources)。解剖素材改编自 Z-Anatomy，遵循 CC BY-SA 4.0，见[解剖许可](License-anatomy.txt)和[耳部许可](License-ear.txt)。
