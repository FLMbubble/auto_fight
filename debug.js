"auto";

// 可视化诊断：只针对 templates/ready.jpg，裁剪并保存检测区域图片并尝试在该区域内匹配模板
try {
    console.show();
    console.log('=== Debug ready visualization start ===');

    // 检查模板
    let tplPath = files.join(files.cwd(), 'templates', 'ready.jpg');
    if (!files.exists(tplPath)) {
        console.log('模板不存在: ' + tplPath);
        toast('模板不存在: ' + tplPath);
        exit();
    }
    let tpl = images.read(tplPath);

    auto.waitFor();
    // 自动点击 iQOO 录屏确认弹窗“立即开始”按钮
    threads.start(function() {
        sleep(800);
        while (true) {
            let btn = text("立即开始").findOne(3000);
            if (btn) {
                try {
                    btn.click();
                    console.log('已自动点击“立即开始”');
                } catch (e) {
                    console.log('自动点击“立即开始”失败: ' + e);
                }
                break;
            }
        }
    });
    // 请求截屏权限并截屏
    if (!requestScreenCapture()) {
        toast('请求截屏权限失败');
        exit();
    }
    // 第一次截屏
    let screen = captureScreen();
    let sw = screen.getWidth();
    let sh = screen.getHeight();
    console.log('screen size: ' + sw + 'x' + sh);

    // 默认使用 mainLoop 中示例的比例区域，可按需修改下面的 ratios
    let ratios = [0.05, 0.05, 0.95, 0.95]; // [xRatio1,yRatio1,xRatio2,yRatio2]
    let x1 = Math.floor(ratios[0] * sw);
    let y1 = Math.floor(ratios[1] * sh);
    let x2 = Math.floor(ratios[2] * sw);
    let y2 = Math.floor(ratios[3] * sh);
    let w = Math.max(1, x2 - x1);
    let h = Math.max(1, y2 - y1);
    console.log('region px: ' + [x1, y1, w, h].join(','));

    // 裁剪并保存该区域，便于可视化查看
    let regionImg = images.clip(screen, x1, y1, w, h);
    let outPath = files.join(files.cwd(), 'debug_ready_region.png');
    try {
        let regionImg = images.clip(screen, x1, y1, w, h);
        let outPath = files.join(files.cwd(), 'debug_ready_region.png');
        images.save(regionImg, outPath);
        console.log('已保存区域图片: ' + outPath);
    } catch (e) {
        console.log('保存区域图片失败: ' + e);
    }

    // 在裁剪区域内进行模板匹配（相对于裁剪图像）
    try {
        let found = findImage(regionImg, tpl, {threshold: 0.8});
        if (found) {
            let centerX = x1 + found.x + Math.floor(tpl.getWidth() / 2);
            let centerY = y1 + found.y + Math.floor(tpl.getHeight() / 2);
            console.log('在区域内找到模板，中心坐标 = ' + centerX + ',' + centerY);
        } else {
            console.log('在区域内未找到模板（threshold=0.8）');
        }
    } catch (e) {
        console.log('匹配时出错: ' + e);
    }

    console.log('=== Debug ready visualization end ===');
} catch (e) {
    console.log('Unexpected error: ' + e);
}

toast('Debug ready 完成，查看控制台和 debug_ready_region.png');
exit();

