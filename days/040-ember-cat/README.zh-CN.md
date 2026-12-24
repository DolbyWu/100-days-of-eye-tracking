# Day 040 · Ember Cat 火花猫

[![Play Ember Cat · WebGPU](media/play.svg)](https://dolbywu.github.io/100-days-of-eye-tracking/days/040-ember-cat/demo/)

[**点击进入网页版 ↗**](https://dolbywu.github.io/100-days-of-eye-tracking/days/040-ember-cat/demo/) · [English](README.md) · [实验过程图集](README.md#earlier-experiments)

[![Play Ember Cat in your browser](media/web-player.png)](https://dolbywu.github.io/100-days-of-eye-tracking/days/040-ember-cat/demo/)

## 网页版怎么玩

请使用支持 WebGPU 并开启硬件加速的浏览器。首次加载约 22 MB，完成后会自动循环播放五秒的动态小猫。**不用安装 Unity，也不用准备 Neon 眼镜。**

点 **AI Performance** 或按 **P** 开关面板。开启摄像头后，前两行显示 MediaPipe 面部与虹膜、手部关键点推理耗时，未识别到目标的帧也计入。GPU 采样小猫的计算和绘制耗时，浏览器不支持时间戳时显示 N/A。FPS 按提交渲染的帧数计算。曲线每 250 毫秒更新均值，保留最近 10 秒，各行独立缩放。

| 想体验什么 | 网页操作 |
| --- | --- |
| 透视骨骼 | 鼠标悬停或手指轻触猫的胸口、头部。底部 **X-ray** 可以开关蓝色骨点。 |
| 观察动作 | 暂停后拖动时间轴选择瞬间。拖动画面环绕观察，滚轮或触屏双指缩放。 |
| 让毛发变成余烬 | 慢慢拉高 **Disperse**，移动指针带动粒子云，拉回 0% 恢复。 |
| 切换七种视图 | 点击模式或按数字键 1–7。小猫抬头时试试 **Motion**，运动快的部分会变亮。 |

### 用普通摄像头模拟眼动

1. 点 **Enable camera**，允许摄像头访问。让脸部光线均匀，保持头部稳定，依次看向五个橙色圆点。等圆点自行移动，无需点击。
2. 从猫胸口看向猫头，蓝色扫描区域会跟着视线移动。偏移时点 **Recalibrate** 重新校准。也可以选 **Skip gaze · Hands only**，用手势控制，鼠标扫描。
3. 左手张开扬起粒子，移动掌心带动云团，握拳聚合。右手摊开，每转腕约 15° 切换一种视图。捏合右手拇指和食指拖动视角，松开停住。
4. 在 **Guide** 里调节扫描半径和旋转灵敏度。按 **R** 重置场景，点击 **Stop camera** 关闭摄像头。

摄像头眼动是近似估计，精度受光线和头部姿态影响。模型按需下载，画面只在浏览器本地处理。拒绝摄像头权限也能用鼠标或触屏玩。

## 从毛发到余烬

一只橘白猫低头进食，再抬起头。你可以把时间停在这一刻，绕到它背后，也可以张开手，让它的毛发像余烬一样从背上升起。眼睛看向胸口，毛色仍然隐约可见，蓝色的肋骨点云从下面浮现。

![从毛发扬起、翻卷成暖色云团，到局部透视](media/Lift-preview.jpg)

前两行从左往右看，依次是完整的猫、毛发松动、颗粒上升和卷入掌心。底行对比胸腔扫描、头骨扫描和原始毛发。图中使用模拟输入，画面由 Unity 实时渲染。

## Unity 版与 Neon 操作

**左手控制粒子。** 先握拳，再慢慢摊开。每个点根据自身高度和随机种子决定何时离开毛发。先沿身体表面升起，再卷向掌心。手完全打开后移动掌心，暖色云团会跟着走。握拳后各点回到当前动画中的位置。左手离开镜头约 0.28 秒后也会开始恢复。

**右手控制材质和视角。** 手掌朝向摄像头，像拧旋钮一样转动手腕。以张掌时为起点，每转约 15° 切换一档，反向转则切回。手腕转到尽头时先收拢手指，转回舒适位置再摊开。捏住拇指和食指，水平拖动环绕，垂直拖动俯仰，松开锁定。可以分几次捏合拖动完成一整圈。

**眼睛控制透视。** 戴着 Neon 看向小猫胸口，再移到脸上。注视区域的毛发会变稀，露出随动作变化的蓝色骨点。没有硬边黑圈。眼动丢失时扫描淡出。骨架按照五秒动作手工拟合，颈部和四肢有近似误差，仅作视觉示意。

![相同时间点的多角度观察](media/Orbit-preview.jpg)

上图每隔 90° 取一帧。最终版本允许连续旋转。早期的固定挥动、食指扫描、时间残影和凝视重构已停用。

## 同一只猫的七种呈现

除了原色 Natural，转手腕还能看到下面六种画面。

![上排为透明度、深度、法线，下排为点云、运动和等深线](media/Wrist-preview.jpg)

| 模式 | 观察什么 |
| --- | --- |
| Alpha | 越亮的高斯点在这一刻越不透明 |
| Depth | 按与相机的相对距离着色，转动视角时颜色也会变化 |
| Normals | 用高斯椭球的最短轴近似表面朝向，以 RGB 表示 |
| Points | 缩小点的覆盖面积，让毛发的颗粒结构显露出来 |
| Motion | 用速度着色，小猫抬头时头部会比躯干亮 |
| Contour | 用薄荷色条纹连接相近深度，观察身体起伏 |

## 在 Mac 上运行

使用 Apple Silicon、Metal、Unity 6000.3.23f1 和 Xcode 的 Swift 编译器。在本目录打开终端。约 21 MB 的猫点云已经随项目提供。

```bash
bash wrist.sh
open Build/Wrist.app
```

脚本会编译并签名本地手势插件，构建播放器，然后跑一轮会自动退出的模拟测试。若 Unity 安装位置不同，先把环境变量 `UNITY` 设为编辑器可执行文件的路径。系统询问时允许使用 Mac 摄像头。

### 接入 Neon

Mac 与运行 Companion 的手机连接同一局域网。戴好眼镜，打开 Companion，在项目目录的另一个终端运行以下命令。前两行只需首次安装时执行。

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r Neon/requirements-mapping.txt
./start-neon.sh
```

自动发现失败时，按 Ctrl+C 停止后，用 `./start-neon.sh --device PHONE_IP` 指定 Companion 显示的地址。请把 PHONE_IP 替换为实际地址。默认只在本机 UDP 9039 发送数据，不录制眼动。一次只打开一个播放器。

| 屏幕提示 | 含义与处理 |
| --- | --- |
| WAITING | 没有近期数据，检查桥接脚本和端口 |
| FIND TAGS | 眼镜需要看到屏幕标记，尽量让四角都在视野内，默认至少三个 |
| X-RAY | 已收到屏幕范围内的有效注视点，试着看猫头或肋骨 |

没有眼镜时左右手仍可使用。按 H 开关手势摄像头，T 显示或隐藏定位标记。隐藏标记会影响眼动定位。

| 按键 | 功能 |
| --- | --- |
| 减号 / 等号 | 旋转灵敏度，每次调整 0.25 倍，范围 0.25–2.5 倍 |
| 左右方括号 | 缩小或放大眼动扫描半径 |
| 空格 / R | 暂停捕捉动画 / 恢复默认视角和原色 |
| 鼠标拖动 / 滚轮 | 水平旋转 / 缩放 |
| 上下方向键 | 左手不在镜头内时手动消散或聚合 |
| G / B | 暖光脉冲 / 切换暖色余烬和冷色烟雾 |

## 技术与来源

[渲染器](Assets/Four.cs) 在五秒内循环播放 900,352 个高斯点。每个点都有自己的运动速度和有效时间。[计算着色器](Assets/Resources/Project4.compute) 计算可见点并按深度分组。[粒子变形](Assets/Resources/Drift.cginc) 让深度排序与实际绘制使用相同位置。[手势识别](Tools/Hand.swift) 和[手腕控制](Assets/Swipe.cs) 以掌长归一化捏合距离，低于 0.27 时抓取，达到 0.44 时松开，避免在临界点反复跳动。[屏幕映射](Neon/surface_mapping.py) 把场景相机坐标变换到显示窗口，再由[眼动控制](Assets/Neon.cs) 驱动[蓝色骨点](Assets/Resources/Bone.shader)。

小猫来自 [Blender 官方示例](https://www.blender.org/download/demo-files/#geometry-nodes)《Real-time 4D Gaussian Splatting – Nunchucks & The Cat》，© 2025 Mediastorm & 4DV.ai，采用 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 授权。这里仅提取猫场景，做了裁切、量化和艺术化渲染。暖色粒子视觉灵感来自 [Obscurial · Tinker Day 51](https://dasprinzip.com/tinker/day51/)。[原始数据再生成步骤与署名](README.md#asset-and-credits)。
