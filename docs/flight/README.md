# Warehouse replay · 仓库三维回放

用支持 WebGL 2 的浏览器打开 [index.html](index.html)。下载时保留整个目录，电脑上可双击离线打开。网页只回放两次已完成的仿真。右上角 HD 控制画质，ⓘ 打开实验说明。低画质会降低阴影和绘制分辨率，并停用地坪反射的第二次绘制。无需硬件光追。

拖动旋转，滚轮或双指缩放，右键或双指平移全景。空格切换播放，左右键跳转一秒，数字 1–4 切换镜头。点事件可停到测距、改道、到站或回库时刻。跟车镜头在改道点附近会拉远。透视镜头移至墙外或穿过设备时，会为观察临时隐藏挡住镜头的物体。斜射线和车头射线分别标示测量时刻的读数，短暂保留以便观察。

北侧被堵的布局下，两次无人机均飞行。使用空中报告的一组 32.62 秒回库，仅使用车载测距的一组 40.03 秒回库。两组均到访对侧站点并原箱返回。这个单场景对照不代表飞行总能节省时间。固定高位测距同样识别了本次障碍。

## Use

Open [index.html](index.html) in a WebGL 2 browser. The complete folder works offline. The hosted site also offers the [English video](../media/warehouse.mp4) or [中文视频](../media/warehouse-zh.mp4) outside this directory.

- [Survey at 4.20 s](index.html?lang=en&run=fresh&view=scene&t=4.2) · [Cart rerouting at 5.66 s](index.html?lang=en&run=local&view=cart&t=5.66)
- [Track the drone](index.html?lang=en&view=drone) · [Overhead view](index.html?lang=en&view=map)
- Parameters choose language (`lang=zh` or `en`), record (`run=fresh` or `local`), view (`view=scene`, `cart`, `drone` or `map`) and time in seconds (`t`, initially paused). Without a timestamp the viewer starts playing unless reduced motion is requested.
- HD controls resolution, shadow detail and a blurred planar reflection rasterized from a second camera. Touch devices start with the lighter preset. Lighting, labels and camera cutaways do not affect physics.

## Data and reproduction

The two complete north-blocked runs in `records.js` store timestamps, poses and wheel angles. The viewer interpolates translation and wheel angles linearly and quaternions spherically. Space is in metres with Z up. Horizontal cart speed is finite displacement divided by sample time. Beam endpoints come from the sampled survey-camera pose and measured ranges, or the front sensor pose and range at detour. Beams are held briefly after each sample. Trails mark past samples.

The static `plant.js` data comes from the 860 compiled geometries of the warehouse plant and its original images. The viewer batches by material, adds small bevels and finishes and packs the floor texture as WebP. The cart is procedural with the same chassis, wheel and bin dimensions. Bearings remain rigidly attached to the bin. Badges and tread details are illustrative. See [drone.md](drone.md) for aircraft mesh conversion and rotor animation.

Generate the two records as described in [the warehouse example](../../examples/warehouse/README.md). Then run `python docs/flight/export.py` from the repository root with MuJoCo and Pillow available. This refreshes `plant.js` and `records.js`. Texture encodings may vary by Pillow and libwebp version.

## Bundled assets

- [Three.js 0.180.0](https://www.npmjs.com/package/three/v/0.180.0) with RoundedBoxGeometry, mergeGeometries and RoomEnvironment. [MIT notice](THREE-LICENSE.txt).
- [MuJoCo Menagerie Crazyflie 2](https://github.com/google-deepmind/mujoco_menagerie/tree/0b8773ab17a2472e819ac366cd9f73d4df352435/bitcraze_crazyflie_2). [MIT notice](CF2-LICENSE.txt).
- Space Grotesk Latin variable font from the main site. [SIL Open Font License](SpaceGrotesk-OFL.txt).

To rebuild the rendering library, save this snippet as `engine.js` in a scratch directory. Copy the resulting `dist/engine.js` into the viewer.

```js
import * as THREE from "three";
import { RoundedBoxGeometry } from "three/examples/jsm/geometries/RoundedBoxGeometry.js";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";
import { RoomEnvironment } from "three/examples/jsm/environments/RoomEnvironment.js";
window.THREE = {...THREE, RoundedBoxGeometry, mergeGeometries, RoomEnvironment};
```

```sh
npm install --no-audit --no-fund --ignore-scripts three@0.180.0 esbuild@0.25.10
npx esbuild engine.js --bundle --format=iife --minify --legal-comments=inline --banner:js='/*! Three.js r180 + addons | MIT | See THREE-LICENSE.txt */' --outfile=dist/engine.js
```
