# 素材来源和修改说明 · Sources and changes

## 头戴视频、动作标签和传感器

[OpenGraph Labs · ego-tactile-manipulation](https://huggingface.co/datasets/OpenGraphLabs-Research/ego-tactile-manipulation/tree/90c4e304b8e3a9578d5bb938992206358db1a660) 按 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 发布。作者为 OpenGraph Labs，数据集版本为 `90c4e304b8e3a9578d5bb938992206358db1a660`。仓库根目录下的 `evidence/Cxx/source.json` 记录来源文件、校验值、片段起始位置及相机元数据。

| ID | Episode | 首尾帧均包括 | 衍生内容 |
|---|---:|---|---|
| C18 | 10 | F399–519 | 已旋松的透明盖，取下并放稳 |
| C19 | 30 | F307–550 | 从起翘的纸带边缘逐段剥离 |
| C20 | 32 | F1938–2154 | 夹取及放下气泡膜包裹 |
| C21 | 50 | F437–614 | 喷瓶扳机的四次按压与回弹 |
| C22 | 65 | F280–403 | 掀起瓶盖并离手 |

Modifications to the OpenGraph Labs material include excerpting, H.264 transcoding without sound, cropping for comparison panels, visualization of selected frames, reindexing tactile and IMU signals, 2-D landmark estimation, translations, camera and timing estimates, overlays and paired simulations. The comparison videos contain cropped excerpts alongside simulated views. The separate contact-control videos are simulation only. Decoded-pixel hashes refer to the source before transcoding. All episode indices are local to the named episode, at 30 Hz. Attribution does not imply endorsement. These five excerpts do not include the complete original source containers. No equivalence between raw glove counts and simulated newtons is asserted.

## YAM 4310 assets

I2RT Robotics, [i2rt source revision](https://github.com/i2rt-robotics/i2rt/tree/efd1e43186abfc5a9659d8d50823dbc900198447). The [MIT notice](ego5/assets/LICENSE) and [upstream file inventory](ego5/assets/source.json) are provided. The release uses the linear 4310 gripper XML, three gripper meshes and corresponding body inertias. It adds XYZ translation stages, finite servos, contact proxies and native touch sensors. The visual arm extension does not represent a simulated YAM serial arm. The inventory also records files inspected but not distributed.

## Tracking and assessment

Hand tracking uses [MMPose RTMPose-m hand5 SimCC](https://download.openmmlab.com/mmpose/v1/projects/rtmposev1/onnx_sdk/rtmpose-m_simcc-hand5_pt-aic-coco_210e-256x256-74fb594_20230320.zip). The ONNX weight file is external and is not bundled. Its SHA-256 is `39e858936bca0f94c09847d4e70b68a51d6c0adac61f36b457fcadb54621cd29`.

Case structure, bilingual review templates, and the 56 evaluation requirements come from [SamdianJ/real2sim-solver](https://github.com/SamdianJ/real2sim-solver/tree/9a0eea79b288871a1d543216a18c27771b70dc3c), evaluation schema 2.2.0 and rubric 2.1.0. Local results are self-assessments. No external expert signature, physical performance certificate or endorsement is implied. The CC BY grant above describes the source data. It does not assign that license to unrelated dependencies or code.
