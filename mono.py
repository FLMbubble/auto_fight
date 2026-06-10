#!/usr/bin/env python3
"""
mono.py
ADB + OpenCV 自动化脚本，支持两种点击模式：
  - adb: 使用 adb shell input tap 直接点击设备（推荐）
  - gui: 在宿主机上点击模拟器窗口（需要 pygetwindow + pyautogui），仍需 adb 用于抓屏获取设备分辨率

用法示例：
  python mono.py templates/ready.jpg --mode adb
  python mono.py templates/ready.jpg --mode gui --window-title MuMu --loop

依赖请参见 requirements.txt
"""

import cv2
import numpy as np
import subprocess
import time
import os
import sys
import argparse

# optional imports for GUI mode
try:
	import pyautogui
	import pywinctl as gw
except Exception:
	pyautogui = None
	gw = None


def adb_screencap(timeout=10):
	try:
		p = subprocess.run(["adb", "exec-out", "screencap", "-p"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)
		if p.returncode != 0:
			print('adb screencap failed:', p.stderr.decode(errors='ignore'))
			return None
		data = np.frombuffer(p.stdout, np.uint8)
		img = cv2.imdecode(data, cv2.IMREAD_COLOR)
		return img
	except Exception as e:
		print('adb_screencap exception:', e)
		return None


def load_template(path):
	if not os.path.exists(path):
		print('模板文件不存在:', path)
		return None
	tpl = cv2.imread(path)
	if tpl is None:
		print('无法读取模板图片:', path)
	return tpl


def find_template(screen, tpl, threshold=0.86, region=None):
	search_img = screen
	offx = 0
	offy = 0
	if region:
		x,y,w,h = region
		# clamp
		x = max(0, min(x, screen.shape[1]-1))
		y = max(0, min(y, screen.shape[0]-1))
		w = max(1, min(w, screen.shape[1]-x))
		h = max(1, min(h, screen.shape[0]-y))
		search_img = screen[y:y+h, x:x+w]
		offx, offy = x, y
	
	cv2.imwrite("adb_screen.png", search_img)
	print(f"搜索区域大小: {search_img.shape[1]}x{search_img.shape[0]}, 模板大小: {tpl.shape[1]}x{tpl.shape[0]}")
	res = cv2.matchTemplate(search_img, tpl, cv2.TM_CCOEFF_NORMED)
	min_val, max_val, min_loc, max_loc = cv2.minMaxLoc(res)
	if max_val >= threshold:
		lx = max_loc[0] + offx
		ly = max_loc[1] + offy
		return (lx, ly, max_val)
	return None


def adb_tap(x, y):
	subprocess.run(["adb", "shell", "input", "tap", str(int(x)), str(int(y))])


def ensure_adb_connected():
	try:
		p = subprocess.run(["adb", "get-state"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=2)
		out = p.stdout.decode().strip()
		if out == 'device':
			return True
		# device exists but is offline — try restarting adb daemon
		if out == 'offline':
			print(f'ADB 设备状态为 "{out}"，正在尝试重启 ADB daemon...')
			subprocess.run(["adb", "kill-server"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
			subprocess.run(["adb", "start-server"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
			time.sleep(1)
			p2 = subprocess.run(["adb", "get-state"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=5)
			out2 = p2.stdout.decode().strip()
			if out2 == 'device':
				print('ADB daemon 重启成功，设备已连接。')
				return True
			print(f'ADB 重启后设备状态仍为 "{out2}"，连接失败。')
			return False
		print(f'ADB 未知状态: "{out}"')
		return False
	except Exception as e:
		print(f'ADB 连接检测异常: {e}')
		return False


def crop_and_save(img, cx, cy, w, h, outpath):
	ih, iw = img.shape[:2]
	x = max(0, min(cx - w//2, iw - w))
	y = max(0, min(cy - h//2, ih - h))
	crop = img[y:y+h, x:x+w]
	cv2.imwrite(outpath, crop)
	return (x,y,w,h)


def parse_region_ratio(screen, ratios):
	sw = screen.shape[1]
	sh = screen.shape[0]
	x1 = int(max(0, min(1, ratios[0])) * sw)
	y1 = int(max(0, min(1, ratios[1])) * sh)
	x2 = int(max(0, min(1, ratios[2])) * sw)
	y2 = int(max(0, min(1, ratios[3])) * sh)
	if x2 <= x1 or y2 <= y1:
		return None
	return [x1, y1, x2-x1, y2-y1]


def find_window_by_title(substring):
	if gw is None:
		return None
	wins = gw.getWindowsWithTitle(substring)
	if not wins:
		# try case-insensitive contains
		allwins = gw.getAllTitles()
		for t in allwins:
			if t and substring.lower() in t.lower():
				wins = gw.getWindowsWithTitle(t)
				break
	return wins[0] if wins else None


def map_device_to_window(cx, cy, device_w, device_h, win_left, win_top, win_w, win_h):
	# map device pixel coords (cx,cy) -> window client coords
	sx = win_w / float(device_w)
	sy = win_h / float(device_h)
	x_win = win_left + int(cx * sx)
	y_win = win_top + int(cy * sy)
	return x_win, y_win


def gui_click(window, cx, cy, device_w, device_h):
	# window: pygetwindow window
	left, top = window.left, window.top
	w, h = window.width, window.height
	xw, yw = map_device_to_window(cx, cy, device_w, device_h, left, top, w, h)
	pyautogui.click(xw, yw)
	return xw, yw


def main():
	parser = argparse.ArgumentParser()
	parser.add_argument('template')
	parser.add_argument('--mode', choices=['adb','gui'], default='adb', help='点击模式：adb 或 gui（主机点击）')
	parser.add_argument('--threshold', type=float, default=0.86)
	parser.add_argument('--region', nargs=4, type=float)
	parser.add_argument('--loop', action='store_true', help='已废弃，脚本默认循环执行')
	parser.add_argument('--once', action='store_true', help='仅执行一次，匹配到点击后退出')
	parser.add_argument('--interval', type=float, default=0.5, help='循环检测间隔（秒），默认0.5')
	parser.add_argument('--debug-dir', default='debug_out')
	parser.add_argument('--window-title', help='GUI 模式下模拟器窗口标题的子串，例如 MuMu')
	args = parser.parse_args()

	tpl = load_template(args.template)
	if tpl is None:
		sys.exit(1)

	os.makedirs(args.debug_dir, exist_ok=True)

	if args.mode == 'adb' and not ensure_adb_connected():
		print('ADB 未连接到设备，请确保模拟器已启动并启用 ADB。')
		sys.exit(1)

	if args.mode == 'gui':
		if pyautogui is None or gw is None:
			print('GUI 模式需要安装 pyautogui 和 pygetwindow。运行: pip install pyautogui pygetwindow')
			sys.exit(1)
		if args.window_title is None:
			print('请通过 --window-title 指定模拟器窗口标题的子串，例如 MuMu')
			sys.exit(1)

	print(f'开始循环检测，间隔 {args.interval}s，模板: {args.template}，按 Ctrl+C 停止')
	iter_no = 0
	try:
		while True:
			screen = adb_screencap()
			if screen is None:
				print('抓屏失败，重试中...')
				time.sleep(1)
				continue

			region = None
			if args.region:
				region = parse_region_ratio(screen, args.region)
				if region is None:
					print('region 参数无效')
					time.sleep(1)
					continue

			found = find_template(screen, tpl, threshold=args.threshold, region=region)
			if not found:
				# 静默跳过，减少日志刷屏；如需看日志可注释下面这行
				# print(f'[{iter_no}] 未匹配')
				iter_no += 1
				time.sleep(args.interval)
				continue

			lx, ly, score = found
			cx = lx + tpl.shape[1]//2
			cy = ly + tpl.shape[0]//2
			print(f'[{iter_no}] 匹配到模板: leftTop=({lx},{ly}), score={score:.3f}, clickCenter=({cx},{cy})')

			outpath = os.path.join(args.debug_dir, f'click_area_{iter_no}.png')
			crop_and_save(screen, cx, cy, 500, 100, outpath)
			print(f'[{iter_no}] 已保存截图: {outpath}')

			if args.mode == 'adb':
				adb_tap(cx, cy)
				print(f'[{iter_no}] 已执行 adb tap')
			else:
				win = find_window_by_title(args.window_title)
				if not win:
					print('未找到匹配的窗口，请检查 --window-title')
				else:
					device_w = screen.shape[1]
					device_h = screen.shape[0]
					xw, yw = gui_click(win, cx, cy, device_w, device_h)
					print(f'[{iter_no}] 在窗口点击: ({xw},{yw})')

			if args.once:
				print('--once 模式，点击后退出')
				break

			iter_no += 1
			# 点击后稍等，让界面反应，避免重复匹配同一个图标
			time.sleep(max(0.8, args.interval))
	except KeyboardInterrupt:
		print(f'\n用户中断，共检测 {iter_no + 1} 轮')

if __name__ == '__main__':
	main()
