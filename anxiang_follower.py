#!/usr/bin/env python3
"""
anxiang.py
多阶段自动化脚本，基于 mono.py 的 ADB + OpenCV 组件。

流水线阶段：
  1. 检测 anxiang/test_start.png  → 匹配则点击，进入阶段2
  2. 检测 anxiang/test_auto.png   → 匹配则点击，进入阶段3；不匹配也点击一次（重试），继续检测
  3. 等待 anxiang/test_jiesuan.png → 必须匹配才点击，否则等待；点击后进入阶段4
  4. 检测 anxiang/test_again.png  → 匹配则点击，回到阶段1
"""

import cv2
import numpy as np
import subprocess
import time
import os
import sys
import argparse


# ============================================================
# 复用 mono.py 核心工具函数
# ============================================================

def adb_screencap(args,timeout=10):
    try:
        if args.device_id:
            p = subprocess.run(
                ["adb", "-s", args.device_id, "exec-out", "screencap", "-p"],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout,
            )
        else:
            p = subprocess.run(
                ["adb", "exec-out", "screencap", "-p"],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout,
            )
        if p.returncode != 0:
            print("adb screencap failed:", p.stderr.decode(errors="ignore"))
            return None
        data = np.frombuffer(p.stdout, np.uint8)
        return cv2.imdecode(data, cv2.IMREAD_COLOR)
    except Exception as e:
        print("adb_screencap exception:", e)
        return None


def load_template(path):
    if not os.path.exists(path):
        print("模板文件不存在:", path)
        return None
    tpl = cv2.imread(path)
    if tpl is None:
        print("无法读取模板图片:", path)
    return tpl


def find_template(screen, tpl, threshold=0.86, region=None):
    search_img = screen
    offx, offy = 0, 0
    if region:
        x, y, w, h = region
        x = max(0, min(x, screen.shape[1] - 1))
        y = max(0, min(y, screen.shape[0] - 1))
        w = max(1, min(w, screen.shape[1] - x))
        h = max(1, min(h, screen.shape[0] - y))
        search_img = screen[y:y + h, x:x + w]
        offx, offy = x, y

    cv2.imwrite("adb_screen.png", search_img)
    res = cv2.matchTemplate(search_img, tpl, cv2.TM_CCOEFF_NORMED)
    _, max_val, _, max_loc = cv2.minMaxLoc(res)
    if max_val >= threshold:
        return (max_loc[0] + offx, max_loc[1] + offy, max_val)
    return None


def adb_tap(args,x, y):
    if args.device_id:
        subprocess.run(["adb", "-s", args.device_id, "shell", "input", "tap", str(int(x)), str(int(y))])
    else:
        subprocess.run(["adb", "shell", "input", "tap", str(int(x)), str(int(y))])


def ensure_adb_connected(args):
    try:
        if args.device_id:
            p = subprocess.run(
                ["adb", "-s", args.device_id, "get-state"],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=2
            )
        else:
            p = subprocess.run(
                ["adb", "get-state"],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=2
            )
        out = p.stdout.decode().strip()
        if out == "device":
            return True
        if out == "offline":
            print(f'ADB 设备状态为 "{out}"，正在尝试重启 ADB daemon...')
            subprocess.run(["adb", "kill-server"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            subprocess.run(["adb", "start-server"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            time.sleep(1)
            p2 = subprocess.run(
                ["adb", "get-state"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=5
            )
            out2 = p2.stdout.decode().strip()
            if out2 == "device":
                print("ADB daemon 重启成功，设备已连接。")
                return True
            print(f'ADB 重启后设备状态仍为 "{out2}"，连接失败。')
            return False
        print(f'ADB 未知状态: "{out}"')
        return False
    except Exception as e:
        print(f"ADB 连接检测异常: {e}")
        return False


def crop_and_save(img, cx, cy, w, h, outpath):
    ih, iw = img.shape[:2]
    x = max(0, min(cx - w // 2, iw - w))
    y = max(0, min(cy - h // 2, ih - h))
    crop = img[y:y + h, x:x + w]
    # cv2.imwrite(outpath, crop)


# ============================================================
# 阶段配置
# ============================================================

STAGES = [
    {
        "name": "start",
        "template": "anxiang/test_ready.png",
        "mode": "match_then_click",     # 匹配到才点击，否则循环检测
        "wait_interval": 1.0, 
        "desc": "检测开始按钮 → 点击",
        "verify_click": True,          # 点击后验证：循环检测模板是否消失，确保点击生效
    },
    {
        "name": "auto",
        "template": "anxiang/test_auto.png",
        "mode": "match_then_click",      # 匹配到才点击，进入下一阶段
        "desc": "检测自动按钮 → 点击",
    },
    {
        "name": "jiesuan",
        "template": "anxiang/test_jiesuan.png",
        "mode": "wait_then_click",      # 必须等到匹配才点击，否则等待
        "wait_interval": 10.0,              # 等待时的检测间隔（秒）
        "desc": "等待结算画面 → 点击",
        "verify_click": True,          # 点击后验证：循环检测模板是否消失，确保点击生效
    },
    {
        "name": "again",
        "template": "anxiang/test_again.png",
        "mode": "match_then_click",     # 匹配到才点击，否则循环检测
        "wait_interval": 1.0, 
        "desc": "检测再来一次 → 点击",
        "verify_click": True,          # 点击后验证：循环检测模板是否消失，确保点击生效
    },
]


# ============================================================
# 主逻辑
# ============================================================

def verify_click_disappeared(args,tpl, threshold, check_interval, max_retries, stage_name):
    """
    点击后验证：循环检测模板是否从屏幕上消失。
    返回 True 表示点击成功（模板消失），False 表示超时后仍然存在。
    """
    for attempt in range(1, max_retries + 1):
        time.sleep(check_interval)
        screen = adb_screencap(args)
        if screen is None:
            print(f"  [{stage_name}] 验证抓屏失败 (attempt {attempt})")
            continue
        if find_template(screen, tpl, threshold=threshold) is None:
            # 模板消失了，点击成功
            return True
        print(f"  [{stage_name}] 点击未生效 (attempt {attempt}/{max_retries})，重试点击...")
        # 模板还在，重试点击
        found = find_template(screen, tpl, threshold=threshold)
        if found:
            lx, ly, _ = found
            cx = lx + tpl.shape[1] // 2
            cy = ly + tpl.shape[0] // 2
            adb_tap(args, cx, cy)
    return False


def run_stage(stage, args, debug_dir):
    """运行单个阶段，返回 (screen_after_click, click_count)。"""
    tpl = load_template(stage["template"])
    if tpl is None:
        print(f"[{stage['name']}] 模板加载失败，跳过此阶段")
        return None, 0

    click_count = 0
    verify_click = stage.get("verify_click", False)

    while True:
        screen = adb_screencap(args)
        if screen is None:
            print(f"[{stage['name']}] 抓屏失败，重试...")
            time.sleep(1)
            continue

        found = find_template(screen, tpl, threshold=args.threshold)

        if not found:
            time.sleep(args.interval)
            if stage["mode"] == "wait_then_click":
                print(f"[{stage['name']}] 等待中... 模板未匹配")
            time.sleep(stage.get("wait_interval", 10))
            continue

        lx, ly, score = found
        cx = lx + tpl.shape[1] // 2
        cy = ly + tpl.shape[0] // 2

        print(f"[{stage['name']}] {stage['desc']}: center=({cx},{cy}), score={score:.3f}")
        adb_tap(args, cx, cy)
        
        # 点击后验证（仅对标记了 verify_click 的阶段）
        if verify_click:
            ok = verify_click_disappeared(
                args,tpl, args.threshold,
                args.verify_interval, args.verify_retries,
                stage['name'],
            )
            if ok:
                print(f"  [{stage['name']}] 点击验证通过")
            else:
                print(f"  [{stage['name']}] 点击验证超时（{args.verify_retries}次重试后模板仍存在），陷入循环")
                continue  # 继续循环检测和点击



        click_count += 1

                # 等待界面响应后进入下一阶段
        time.sleep(max(0.8, args.wait_after_click))
        return screen, click_count


def main():
    parser = argparse.ArgumentParser(description="anxiang - 多阶段自动化脚本")
    parser.add_argument("--threshold", type=float, default=0.86, help="模板匹配阈值")
    parser.add_argument("--interval", type=float, default=0.5, help="检测间隔（秒）")
    parser.add_argument("--verify-interval", type=float, default=3, help="点击后验证间隔（秒）")
    parser.add_argument("--verify-retries", type=int, default=10, help="点击后验证重试次数")
    parser.add_argument("--device_id", type=str, default=None, help="设备 ID")
    parser.add_argument("--wait-after-click", type=float, default=1.5,
                        help="点击后等待界面响应的时间（秒）")
    parser.add_argument("--debug-dir", default="anxiang_debug", help="调试截图目录")
    parser.add_argument("--rounds", type=int, default=0,
                        help="执行轮数，0 表示无限循环（默认）")
    args = parser.parse_args()

    # 检查模板文件是否存在
    for stage in STAGES:
        if not os.path.exists(stage["template"]):
            print(f"错误: 模板文件不存在: {stage['template']}")
            print("请将模板图片放入 anxiang/ 目录:")
            print("  anxiang/test_start.png")
            print("  anxiang/test_auto.png")
            print("  anxiang/test_jiesuan.png")
            print("  anxiang/test_again.png")
            sys.exit(1)

    if not ensure_adb_connected(args):
        print("ADB 未连接到设备，请确保模拟器已启动并启用 ADB。")
        sys.exit(1)

    os.makedirs(args.debug_dir, exist_ok=True)

    round_num = 0
    max_rounds = args.rounds if args.rounds > 0 else float("inf")

    print("=" * 50)
    print("anxiang 多阶段脚本启动")
    for i, s in enumerate(STAGES, 1):
        print(f"  阶段{i}: [{s['name']}] {s['desc']} ({s['template']})")
    print("=" * 50)

    try:
        while round_num < max_rounds:
            round_num += 1
            print(f"\n--- 第 {round_num} 轮 ---")

            for i, stage in enumerate(STAGES, 1):
                print(f"  → 阶段{i} [{stage['name']}]: {stage['desc']}")
                _, clicks = run_stage(stage, args, args.debug_dir)
                print(f"  ← 阶段{i} 完成，点击 {clicks} 次")

    except KeyboardInterrupt:
        print(f"\n用户中断，已完成 {round_num} 轮")


if __name__ == "__main__":
    main()
