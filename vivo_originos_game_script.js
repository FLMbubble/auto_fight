"auto";

// vivo OriginOS 5 通用游戏自动脚本示例
// 说明：请将截图模板放在同级目录的 templates 文件夹中。
// 支持图片识别和点击操作，可根据游戏画面内容自定义模板。

let stopRequested = false;

function init() {
    auto.waitFor();
    // AutoX 已开启无障碍服务时，自动点击 iQOO 截屏确认弹窗的“立即开始”按钮
    setupStopListener();
    if (!requestScreenCapture()) {
        toast("请求截屏权限失败，请允许屏幕录制");
        exit();
    }
    console.show();
    console.log("Auto.Xs 游戏脚本已启动");
    // Diagnostic: print current working directory and templates listing
    try {
        let cwd = files.cwd();
        console.log('Script cwd: ' + cwd);
        let templatesDir = files.join(cwd, 'templates');
        if (files.exists(templatesDir)) {
            let items = files.listDir(templatesDir);
            console.log('Templates found at: ' + templatesDir + ' -> ' + items.join(', '));
        } else {
            console.log('Templates dir not found at: ' + templatesDir);
            try {
                let rootList = files.listDir(cwd);
                console.log('Files in cwd: ' + rootList.join(', '));
            } catch (err) {
                console.log('无法列出 cwd 内容: ' + err);
            }
        }
    } catch (err) {
        console.log('诊断读取文件系统出错: ' + err);
    }
}

function setupStopListener() {
    threads.start(function() {
        events.observeKey();
        events.onKeyDown("volume_down", function() {
            toast("检测到音量下键，脚本停止");
            stopRequested = true;
            exit();
        });
    });
}

function capture() {
    let img = captureScreen();
    if (!img) {
        toast("截屏失败");
        exit();
    }
    return img;
}

// 返回右下角区域坐标 [x, y, w, h]
function getBottomRightRegion(screen, widthDivisor, heightDivisor) {
    widthDivisor = widthDivisor || 4.5;
    heightDivisor = heightDivisor || 10;
    let sw = screen.getWidth();
    let sh = screen.getHeight();
    let w = Math.max(1, Math.floor(sw / widthDivisor));
    let h = Math.max(1, Math.floor(sh / heightDivisor));
    let x = sw - w;
    let y = sh - h;
    return [x, y, w, h];
}

// 将传入的 region 规范化为 [x,y,w,h]
function computeRegion(screen, region) {
    if (!region) return null;
    if (Array.isArray(region) && region.length === 4) {
        // 支持固定格式 [x1Ratio, y1Ratio, x2Ratio, y2Ratio]
        if (region.every(v => typeof v === 'number' && v >= 0 && v <= 1)) {
            let sw = screen.getWidth();
            let sh = screen.getHeight();
            let x1 = Math.floor(Math.max(0, Math.min(region[0], 1)) * sw);
            let y1 = Math.floor(Math.max(0, Math.min(region[1], 1)) * sh);
            let x2 = Math.floor(Math.max(0, Math.min(region[2], 1)) * sw);
            let y2 = Math.floor(Math.max(0, Math.min(region[3], 1)) * sh);
            x1 = Math.max(0, Math.min(x1, sw - 1));
            y1 = Math.max(0, Math.min(y1, sh - 1));
            x2 = Math.max(0, Math.min(x2, sw));
            y2 = Math.max(0, Math.min(y2, sh));
            if (x2 <= x1 || y2 <= y1) {
                console.log(`computeRegion: 无效比例区域 ${region.join(',')}，计算后 x1=${x1}, y1=${y1}, x2=${x2}, y2=${y2}`);
                return null;
            }
            let w = x2 - x1;
            let h = y2 - y1;
            console.log(`computeRegion: screen=${sw}x${sh}, region=${region.join(',')} => [${x1},${y1},${w},${h}]`);
            return [x1, y1, w, h];
        }
        console.log('computeRegion: region 必须为 0..1 比例数组');
        return null;
    }
    if (typeof region === 'string') {
        if (region === 'bottomRight') return getBottomRightRegion(screen);
        return null;
    }
    return null;
}

function loadTemplate(name) {
    // Try multiple candidate locations to improve compatibility across devices
    let candidates = [];
    try {
        candidates.push(files.join(files.cwd(), 'templates', name));
        candidates.push(files.join(files.cwd(), name));
    } catch (e) {
        console.log('构建候选路径时出错: ' + e);
    }
    // common Android sdcard path fallbacks
    candidates.push(files.join('/storage/emulated/0', '脚本', 'templates', name));
    candidates.push(files.join('/sdcard', '脚本', 'templates', name));

    for (let i = 0; i < candidates.length; i++) {
        let path = candidates[i];
        try {
            if (files.exists(path)) {
                let tpl = images.read(path);
                if (tpl) {
                    console.log(`加载模板: ${path}，模板尺寸: ${tpl.getWidth()}x${tpl.getHeight()}`);
                    return tpl;
                }
                console.log('模板文件存在但读取失败: ' + path);
            }
        } catch (e) {
            console.log('读取模板时出错: ' + e);
        }
    }

    toast('模板不存在，已尝试路径示例（检查 templates 文件夹）');
    console.log('尝试的路径：');
    for (let p of candidates) console.log(' - ' + p);
    return null;
}

function findAndClick(templateName, threshold, region, description) {
    threshold = threshold || 0.8;
    description = description || templateName;
    let tpl = loadTemplate(templateName);
    if (!tpl) return false;
    let screen = capture();
    console.log(`screen: ${screen.getWidth()}x${screen.getHeight()}, tpl: ${tpl.getWidth()}x${tpl.getHeight()}, threshold: ${threshold}`);
    let normRegion = computeRegion(screen, region);
    let regionImg = null;
    if (normRegion) {
        console.log('计算到识别区域: ' + normRegion.join(','));
        if (normRegion[2] <= 0 || normRegion[3] <= 0) {
            console.log('无效区域尺寸，跳过保存和搜索: ' + normRegion.join(','));
            return false;
        }
        console.log('使用区域搜索: ' + normRegion.join(','));
        try {
            regionImg = images.clip(screen, normRegion[0], normRegion[1], normRegion[2], normRegion[3]);
            if (regionImg) {
                console.log(`regionImg 尺寸: ${regionImg.getWidth()}x${regionImg.getHeight()}，原区域: ${normRegion.join(',')}`);
                let safeName = description.replace(/[\\/:*?"<>|]/g, '_');
                let savePath = files.join(files.cwd(), `${safeName}.png`);
                images.save(regionImg, savePath);
                console.log('已保存候选区域截图: ' + savePath);
            } else {
                console.log('images.clip 返回 null，区域裁剪失败');
            }
        } catch (e) {
            console.log('保存候选区域截图失败: ' + e);
        }
    }
    let point;
    let usedFullScreenSearch = false;
    if (normRegion && regionImg) {
        point = findImage(regionImg, tpl, {threshold: threshold});
        if (!point) {
            console.log('区域搜索失败，尝试全屏搜索');
            point = findImage(screen, tpl, {threshold: threshold});
            usedFullScreenSearch = true;
            if (point) {
                console.log(`全屏搜索命中 point: (${point.x}, ${point.y})`);
            }
        }
    } else {
        point = findImage(screen, tpl, {threshold: threshold});
        if (point) {
            console.log(`全屏搜索命中 point: (${point.x}, ${point.y})`);
        }
    }
    if (!point) {
        console.log('未找到匹配目标');
    }
    if (point) {
        let rx = Math.round(point.x + tpl.getWidth() / 2);
        let ry = Math.round(point.y + tpl.getHeight() / 2);
        if (normRegion && regionImg && !usedFullScreenSearch) {
            rx += normRegion[0];
            ry += normRegion[1];
        }
        try {
            let clipWidth = Math.min(500, screen.getWidth());
            let clipHeight = Math.min(100, screen.getHeight());
            let clipX = Math.max(0, Math.min(rx - Math.floor(clipWidth / 2), screen.getWidth() - clipWidth));
            let clipY = Math.max(0, Math.min(ry - Math.floor(clipHeight / 2), screen.getHeight() - clipHeight));
            try {
                let clickArea = images.clip(screen, clipX, clipY, clipWidth, clipHeight);
                if (clickArea) {
                    let clickAreaPath = files.join(files.cwd(), `${description.replace(/[\\/:*?"<>|]/g, '_')}_click_area.png`);
                    images.save(clickArea, clickAreaPath);
                    console.log(`已保存点击附近区域截图: ${clickAreaPath}，区域: [${clipX},${clipY},${clipWidth},${clipHeight}]`);
                } else {
                    console.log('clickArea images.clip 返回 null，无法保存附近区域截图');
                }
            } catch (e) {
                console.log('保存点击附近区域截图失败: ' + e);
            }
            press(rx, ry, 80);
            console.log(`按下点击: ${description} => (${rx}, ${ry}), duration=80ms`);
            console.log(`点击坐标 rx,ry: (${rx}, ${ry})`);
        } catch (e) {
            console.log(`press 失败，退回 click: ${e}`);
            click(rx, ry);
            console.log(`点击: ${description} => (${rx}, ${ry})`);
            console.log(`点击坐标 rx,ry: (${rx}, ${ry})`);
        }
        sleep(random(600, 1000));
        return true;
    }
    return false;
}

function randomSleep(min, max) {
    sleep(random(min, max));
}

function mainLoop() {
    let step = 0;
    while (true) {
        if (stopRequested) {
            console.log('停止请求已收到，退出脚本');
            toast('脚本已停止');
            exit();
        }
        try {
            // 示例：使用固定比例区域 [左上 x 比例, 左上 y 比例, 右下 x 比例, 右下 y 比例]
            if (findAndClick('ready.jpg', 0.75, [0.7, 0.7, 0.99, 0.95], '开始战斗')) {
                step = 1;
            }
            // if (findAndClick('confirm.png', 0.85, [0.75, 0.80, 0.98, 0.97], '确认按钮')) {
            //     step = 2;
            // }
            // if (findAndClick('reward_collect.png', 0.85, [0.70, 0.82, 0.98, 0.96], '领取奖励')) {
            //     step = 3;
            // }
            // if (findAndClick('close_dialog.png', 0.85, [0.72, 0.86, 0.98, 0.99], '关闭弹窗')) {
            //     step = 4;
            // }
            if (step === 0) {
                console.log('未检测到可点击目标，继续等待...');
            }
            randomSleep(1000, 1800);
        } catch (e) {
            console.error('运行异常', e);
            toast('脚本异常，已停止');
            exit();
        }
    }
}

init();
mainLoop();
