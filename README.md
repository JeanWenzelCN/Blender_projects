# Blender_projects — 重庆 · 朝天门 · 阴雨傍晚

一个完全**程序化（procedural）**的 bpy 场景：重庆朝天门两江汇流处（渝中半岛尖端），
阴雨 + 江雾 + 傍晚蓝调时刻，配上一条无人机运镜，并全程在 **GitHub Actions**
的 runner 上用 Cycles（CPU）渲染出图/出片。

> 没有任何贴图、模型等外部素材，全部由 `bpy` 代码生成：
> 建筑窗格是 Brick 纹理做的程序化幕墙，雾是体积散射，雨是 2 万个细长面片，
> 水面是双层噪声 Bump 的湿反射水面。

```
scenes/
  ctm_core.py          节点/网格/材质/摆放 等底层工具（约 600 行）
  chaotianmen_rain.py  场景搭建 + 灯光 + 运镜 + 渲染（约 1400 行）
.github/
  workflows/render.yml  GitHub Actions 工作流
  scripts/setup_blender.sh   在 runner 上装 Blender 4.2 LTS（多镜像回退）
  scripts/make_video.sh      ffmpeg 合成 mp4 + 联系表
```

## 场景内容（画面细节）

| 元素 | 说明 |
| --- | --- |
| 重庆来福士广场 | 8 座收分椭圆塔楼（最高 356 m），4 条竖向 LED 灯带 + 冠部环灯 + 航空障碍灯 |
| 水晶连廊 | 300 m 弧形玻璃廊桥（曲线倒角管体），悬挑尖梢，内部暖光幕墙 |
| 朝天门广场 / 码头 | 阶梯码头、灯柱、26 + 10 个打伞剪影、趸船、客运站楼 |
| 千厮门大桥 | 单塔斜拉桥，弯月形“风帆”桥塔 + 12 对扇形拉索 + 桥面路灯 + 车流光轨 |
| 东水门大桥 | 同款姊妹桥，跨长江 |
| 朝天门长江大桥 | 下游 1.5 km 处钢拱桥（两片拱肋 + 吊杆），雾中剪影 |
| 洪崖洞 | 11 层吊脚楼（99 间屋 + 帐篷屋顶），每层红灯笼串，暖黄泛光 |
| 重庆大剧院 | 江北嘴 4 块倾斜玻璃体块 + 灯带 |
| 长江索道 | 双缆 + 轿厢 + 两岸站房 |
| 两江游 | 4 层游船（船壳/甲板/舷侧 LED/桅灯/尾迹）+ 7 艘江面小船 |
| 城市体量 | ~770 栋随机高楼：4 套程序化幕墙（点灯率/冷暖色/反射率各异）、霓虹竖招、楼层灯带 |
| 雾 | 全局体积散射雾 + 江面低空噪声雾层（随高度衰减） |
| 雨 | 约 19,000 条雨丝（双十字面片，逐条亮度随机），跟着镜头走、用 driver 下落 |
| 水面 | 湿反射：双层噪声 Bump（涌浪 + 雨滴涟漪）+ 粗糙度噪声变化 |
| 霓虹文字 | 朝天门 / 来福士 / 洪崖洞 / 重庆 / 两江游 / 大剧院 / 火锅（思源黑体 OTF） |
| 后期 | Glare(Bloom/Fog Glow) + Lens Distortion(色散)，AgX Medium High Contrast |

## 运镜（24 fps，默认 96 帧 = 4 s）

`scenes/chaotianmen_rain.py :: setup_camera`

| 时间 | 机位 (x, y, z) | 看点 | 效果 |
| --- | --- | --- | --- |
| 0 % | (930, 300, **5 m**) | (60, 20, 110) | 贴着两江汇流口水皮起飞，23 mm 广角，雨丝从镜头前掠过，江雾压在水面 |
| 20 % | (760, 215, 12 m) | (40, 25, 130) | 前推，千厮门大桥 / 洪崖洞暖光从左侧滑入 |
| 40 % | (560, 90, 28 m) | (15, 30, 160) | 沿嘉陵江口右转，塔群抬头压满画面 |
| 60 % | (400, -70, 50 m) | (-10, 25, 195) | 绕过朝天门广场上空，码头灯柱 / 伞影 / 游船滑出画外 |
| 80 % | (470, -250, 88 m) | (-20, 20, 210) | 跨到长江侧，向后拉 + 抬升，焦距推到 32 mm |
| 100 % | (330, -330, **140 m**) | (0, 15, 195) | 稳定在江面上回望：8 座塔 + 300 m 水晶连廊 + 悬挑尖梢全部入画，水面反光在下三分之一 |

实现细节：
* 6 个控制点做 **Catmull-Rom** 插值，时间用 `0.68*t + 0.32*smoothstep(t)` 做缓入缓出。
* **手持抖动**：每轴 3 个低频正弦叠加（机位幅度 ~0.10 m，目标点 ~0.55 m），每 2 帧打一个关键帧。
* 相机用 `TRACK_TO` 约束盯住 `CAM_TGT` 空物体，焦点跟目标点、f/4 景深，焦距 23 → 32 mm。
* **自动曝光渐变**：`exposure_for_frame()` 让曝光从 **+0.70 EV**（贴水面、画面暗）平滑收到
  **−0.50 EV**（贴塔楼、画面亮），避免整条镜头忽明忽暗。
* 动画模式打开 **motion blur**（shutter 0.5），镜头和雨一起糊；静帧关闭。

## 怎么渲染

### GitHub Actions（默认）

Actions → **CTM Rain Render** → *Run workflow*：

| input | 含义 | 默认 |
| --- | --- | --- |
| `mode` | `preview` / `still` / `anim` / `both` | `preview` |
| `still_w` / `still_samples` | 静帧分辨率、采样 | 960 / 40 |
| `anim_w` / `anim_samples` | 动画分辨率、采样 | 480 / 16 |
| `frames` | 动画帧数（24 fps） | 72 |
| `exposure` | 曝光补偿 EV | 0.0 |

* `preview` = 360 px / 10 spp 的冒烟测试（约 1 分钟）
* `both` = 3 张静帧（首/中/尾帧）+ 72 帧动画 → `chaotianmen_rain.mp4`
* 产物在 run 页面底部的 **Artifacts**（`render_out/**` + `render.log`）

Workflow 逻辑：
1. `setup_blender.sh` 在 runner 上下载 Blender 4.2 LTS（官方站 → 阿里云 → 清华 → Clarkson → NLUUG 依次回退，全失败则 `apt install blender`）。
2. `blender -b --factory-startup -P scenes/chaotianmen_rain.py`（CPU Cycles + OIDN 降噪）。
3. `make_video.sh` 用 ffmpeg 把帧序列编码为 mp4 并生成联系表。
4. 脚本内置**时间预算保护**：动画渲染超时会自动降采样/降分辨率以保证跑完。

`push` 到 `scenes/**` 或 `.github/**` 会自动跑一次 `preview` 冒烟测试。

### 本机（可选）

```bash
blender -b -P scenes/chaotianmen_rain.py -- mode=both
# 或
RENDER_MODE=anim ANIM_FRAMES=96 ANIM_W=640 ANIM_SAMPLES=24 blender -b -P scenes/chaotianmen_rain.py
```

### 可调参数（环境变量 / `-- key=value`）

`mode`, `still_w`, `still_samples`, `anim_w`, `anim_samples`, `frames`,
`exposure`, `out`, `budget`, `seed`, `fog`（雾浓度倍数）, `rain`（雨量倍数）,
`preview`, `CJK_FONT`（中文字体路径）。

## 实测耗时（GitHub-hosted ubuntu-latest, 4 vCPU, Cycles CPU + OIDN）

| 任务 | 分辨率 / 采样 | 单帧 | 合计 |
| --- | --- | --- | --- |
| scene build（2366 objects / ~112k tris） | — | — | **0.8 s** |
| preview 冒烟（3 张静帧） | 360×202 / 10 spp | **6 s** | 19 s |
| still（3 张：首 / 中 / 尾帧） | 960×540 / 32 spp | **140 s** | 401 s |
| anim（96 帧 = 4 s @24 fps） | 480×270 / 14 spp + 运动模糊 | **17.5 s** | 1679 s（28 min） |

整个 job 还包括 checkout + apt + 下载 Blender（~40 s）+ 上传 artifact，
`anim` 那次 job 一共 **29 分钟**（timeout 设的是 240 分钟，脚本另有 90 分钟预算保护）。

调光过程（`look-dev` 的 7 次提交，用直方图 p1/p50/p90/p99 + 过曝比例来定标）：
`emission 11–16 → 1.3–1.7`、`mist density 0.010 → 0.0026`、`haze 0.00055 → 0.00032`、
`LED 灯带/塔冠 9 → 3.4`、`点灯率 0.46 → 0.20~0.32`、`天空 ×0.6`、`曝光渐变 +0.70 → −0.50 EV`。

## 关于“准 3A”的实话

这是纯程序化、无贴图资产、**CPU 渲染在免费 runner 上**的版本：

* 已经做到的：真实尺度（米）建模、体积雾/湿反射/体积光、上千栋带窗格建筑、
  地标建筑可辨识、Bloom + 色散 + AgX、运动模糊、手持感运镜、雨丝 + 涟漪。
* 还达不到的：商业 3A 那种手工建模/扫描贴图/法线细节、SSR/GI 级反射、
  角色与道具级别近景。runner 只有 4 vCPU，没有 GPU，动辄要跑几十分钟到几小时，
  分辨率和采样数被预算卡着。

想更接近“3A”观感，优先顺序建议：
`still_w=1920 still_samples=128`（静帧拉满，成本可控）→ `frames=120 anim_w=960`
→ 把 `mat_facade` 的 `cell_w/floor_h/lit` 调细 + 给塔楼加 `bevel` 与玻璃细节。

---
生成：Operit · 2026
