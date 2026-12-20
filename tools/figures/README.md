# Stone 关键帧

[页面](../../index.html)的主图取自 [3.17.0 成功参考](../../evidence/stone/protocol.json)的六个离散姿态。只保留双腕、顶托和参与装盘的盒子。最后一帧隐藏已撤离的腕爪。紫色材质、灯光和展示底座用于阅读。角片用橙色强调。任何物理读数均以原始协议和时钟为准。

[姿态摘录](poses.json)绑定原轨迹 SHA-256。时间按控制步乘 0.04 秒。举例，第 508 步是 20.32 秒。主图显示这一控制步，折角对比片另外按短端角度对齐。

在仓库根目录使用 [3.17 运行环境](../../runners/stone/requirements-3.17.txt) 与 Blender 5.3，可复现单张插图。将 `lift` 换成 `fold`、`hold`、`insert`、`pack` 或 `release` 可切换帧。

```sh
mkdir -p work
python tools/figures/export.py lift work/lift.json
blender -b --factory-startup --python-exit-code 1 -P tools/figures/render.py -- work/lift.json assets/lift.webp 1920 42
```

[夹爪模型与原许可](../../runners/stone/stone/assets/robotiq_2f85/provenance.json)来自 MuJoCo Menagerie。视频封面沿用证据包的关键帧，CPU / GPU 对照封面取自该影片 8.5 秒。
