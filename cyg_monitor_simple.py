from __future__ import annotations

import sys
import re
import json
import time
from datetime import datetime, timedelta
# Windows 终端 UTF-8 输出
if sys.stdout and hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
from pathlib import Path
from contextlib import contextmanager

import httpx

import hashlib
import os

# 浏览器内核装到项目目录（首次在项目根执行: playwright install chromium）
_PROJECT_ROOT = Path(__file__).resolve().parent
os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(_PROJECT_ROOT / ".playwright-browsers")

import ddddocr
import execjs
from PIL import Image
import base64
from urllib.parse import urlparse, urlunparse
import random
from typing import Any

_PROXY_ROTATE_INDEX = 0

# 与脚本同目录放置 tdc.js（从原 simple2 目录拷贝即可）
TDC_PATH = Path(__file__).resolve().with_name("tdc.js")

class TDC:
    def __init__(self, client: httpx.Client, ua, ref):
        self.aid = "2017163193"
        self.base_url = "https://t.captcha.qq.com"
        self.client = client
        self.ua = ua
        self.ref = ref

    @staticmethod
    def md5(text):
        return hashlib.md5(text.encode('utf-8')).hexdigest()

    def download_img(self, img_path: str, img_url: str) -> None:
        parent = os.path.dirname(img_path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        r = self.client.get(
            img_url,
            headers={
                "User-Agent": self.ua,
                "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
                "Referer": self.ref,
            },
        )
        r.raise_for_status()
        Path(img_path).write_bytes(r.content)

    @staticmethod
    def get_pa_calc(
        prefix: str,
        md5_str: str,
        max_attempts: int = 2_000_000,
        max_seconds: float = 8.0,
    ) -> tuple[str, int]:
        u = 0
        start_time = int(time.time() * 1000)
        deadline_ms = start_time + int(max_seconds * 1000)

        while True:
            es = TDC.md5(prefix + str(u))
            if es == md5_str:
                pa = prefix + str(u)
                break
            u += 1
            if u >= max_attempts:
                raise TimeoutError(
                    f"滑块 PoW 超过最大尝试次数({max_attempts})，已中断计算"
                )
            if int(time.time() * 1000) >= deadline_ms:
                raise TimeoutError(
                    f"滑块 PoW 超过最大耗时({max_seconds}s)，已中断计算"
                )

        end_time = int(time.time() * 1000)

        return pa, end_time - start_time

    @staticmethod
    def parse_url(url):
        parsed = urlparse(url)

        base_url = urlunparse((parsed.scheme, parsed.netloc, parsed.path, '', '', ''))

        return base_url

    def verify(self):
        url = f"{self.base_url}/cap_union_prehandle"
        params = {
            "aid": self.aid,
            "protocol": "https",
            "accver": "1",
            "showtype": "popup",
            "ua": base64.b64encode(self.ua.encode("utf-8")).decode("utf-8"),
            "noheader": "1",
            "fb": "1",
            "aged": "0",
            "enableAged": "0",
            "enableDarkMode": "0",
            "grayscale": "1",
            "dyeid": "0",
            "clientype": "2",
            "cap_cd": "",
            "uid": "",
            "lang": "zh",
            "entry_url": self.parse_url(self.ref),
            "elder_captcha": "0",
            "js": "/tcaptcha-frame.d0752eae.js",
            "login_appid": "",
            "wb": "1",
            "version": "1.1.0",
            "subsid": "1",
            "callback": "_aq_956462",
            "sess": ""
        }
        response = self.client.get(url, headers={
            "Accept": "*/*",
            "Accept-Language": "zh,en;q=0.9",
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "Pragma": "no-cache",
            "Referer": "http://tl.cyg.changyou.com/",
            "Sec-Fetch-Dest": "script",
            "Sec-Fetch-Mode": "no-cors",
            "Sec-Fetch-Site": "cross-site",
            "Sec-Fetch-Storage-Access": "active",
            "User-Agent": self.ua
        }, params=params)
        rt = response.text
        rt = rt.replace("_aq_956462(", "")[:-1]
        json_data = json.loads(rt)
        bg_img = json_data['data']['dyn_show_info']['bg_elem_cfg']['img_url']
        slice_img = json_data['data']['dyn_show_info']['sprite_url']
        sess = json_data['sess']
        tdc_path = json_data['data']['comm_captcha_cfg']['tdc_path']
        prefix = json_data['data']['comm_captcha_cfg']['pow_cfg']['prefix']
        ms = json_data['data']['comm_captcha_cfg']['pow_cfg']['md5']
        pa, calc_time = self.get_pa_calc(prefix, ms)
        tdc_resp = self.client.get(
            f"{self.base_url}{tdc_path}",
            headers={
                "User-Agent": self.ua,
                "Accept": "*/*",
                "Referer": "http://tl.cyg.changyou.com/",
            },
        )
        tdc_resp.raise_for_status()

        with open(TDC_PATH, "r") as f:
            js_code = f.read()
            js_code = js_code.replace("#{tdc_code}", tdc_resp.text)
            js_code = js_code.replace("#{ref}", self.ref)
            js_code = js_code.replace("#{ua}", self.ua)

        ctx = execjs.compile(js_code)

        sign_info = ctx.call("getInfo")

        height = json_data['data']['dyn_show_info']['fg_elem_list'][1]['init_pos'][1]
        bg_path = os.path.join('img', 'bg.png')
        slice_path = os.path.join('img', 'slice.png')
        self.download_img(bg_path, f"{self.base_url}{bg_img}")
        self.download_img(slice_path, f"{self.base_url}{slice_img}")

        with Image.open(slice_path) as img:
            cropped_img = img.crop((139, 493, 260, 605))
            rgb_img = cropped_img.convert('RGB')
            rgb_img.save(slice_path)

        det = ddddocr.DdddOcr(det=False, ocr=False, show_ad=False)

        target_bytes = open(slice_path, 'rb').read()

        background_bytes = open(bg_path, 'rb').read()

        res = det.slide_match(target_bytes, background_bytes, simple_target=True)

        dis = res['target'][0]

        data = {
            "collect": sign_info['collect'],
            "tlg": len(sign_info['collect']),
            "eks": sign_info['eks'],
            "sess": sess,
            "ans": "[{\"elem_id\":1,\"type\":\"DynAnswerType_POS\",\"data\":\"" + str(dis) + "," + str(height) + "\"}]",
            "pow_answer": pa,
            "pow_calc_time": calc_time
        }

        response = self.client.post(f"{self.base_url}/cap_union_new_verify", headers={
            "Accept": "application/json, text/javascript, */*; q=0.01",
            "Accept-Language": "zh,en;q=0.9",
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
            "Origin": "https://captcha.gtimg.com",
            "Pragma": "no-cache",
            "Referer": "https://captcha.gtimg.com/",
            "Sec-Fetch-Dest": "empty",
            "Sec-Fetch-Mode": "cors",
            "Sec-Fetch-Site": "cross-site",
            "User-Agent": self.ua
        }, data=data)

        json_data = response.json()

        return [json_data['errorCode'], json_data['ticket'], json_data['randstr']]

BASE_URL = "https://tl.cyg.changyou.com"
DEFAULT_LIST_URL = "https://tl.cyg.changyou.com/goods/public"
DEFAULT_DINGTALK = (
    "https://oapi.dingtalk.com/robot/send?access_token="
    "ccc1edd7bf90fcee71ed05ce4e3cef84b27efa6eacbad532537220da32722770"
)

DEFAULT_CONFIG_FILE = Path(__file__).with_name("cyg_cli_config.json")

# 合规代理与降频仍取决于站点策略；以下仅降低单 IP 与固定节拍风险
DEFAULT_CONFIG = {
    "url": DEFAULT_LIST_URL,
    # 轮与轮之间休眠秒数；0 表示不睡连续刷（易触发风控，按需自调）
    "interval": 0,
    # 目标: 上架到发现尽量控制在该秒数以内（近似上限，受请求耗时影响）
    "target_discovery_sec": 90,
    # 每轮处理开销预留（秒），用于倒推出安全 interval 上限
    "cycle_reserve_sec": 20,
    # 轮询间隔保护区间（秒）
    "min_interval_sec": 45,
    "max_interval_sec": 75,
    "max_pages": 3,
    "detail_threads": 3,
    "dingtalk_url": DEFAULT_DINGTALK,
    "verbose": False,
    "test_serial_num": "202603231611265103",
    # 单代理 URL；与 proxies 都未设置时使用环境变量 HTTPS_PROXY / HTTP_PROXY
    "proxy": "",
    # 多代理列表，监控时每轮轮换（与 proxy 互斥，优先 proxy）
    "proxies": [],
    # 轮询间隔抖动，如 0.1 表示在 interval 上 ±10%；0 为关闭
    "interval_jitter_ratio": 0.0,
    # 列表翻页之间的休眠（秒）
    "page_delay_sec": 0.0,
    # 详情页请求之间的间隔（秒）；0 表示不延迟
    "detail_delay_min_sec": 0.0,
    "detail_delay_max_sec": 0.0,
    # 每轮优先处理最新多少条（建议值，不是硬上限）
    "max_to_check_per_cycle": 5,
    # 列表商品“新鲜窗口”（秒）；超过该窗口后本轮停止继续处理更旧商品
    "list_fresh_window_sec": 300,
    # 遇 403/429 时将代理轮换索引 +1，仅对 proxies 多地址生效，下轮监控使用下一出口
    "rotate_proxy_on_rate_limit": False,
    # True 时用 Playwright 真实浏览器拉列表/详情（需 pip install playwright && playwright install chromium）
    "use_browser": False,
    "browser_headless": True,
    # 单页 goto 超时（毫秒）
    "browser_timeout_ms": 90000,
}

MENPAI_MAP = {
    0: "少林", 1: "明教", 2: "丐帮", 3: "武当", 4: "峨嵋",
    5: "星宿", 6: "天龙", 7: "天山", 8: "逍遥", 10: "慕容",
    11: "唐门", 12: "鬼谷", 13: "桃花岛", 14: "绝情谷", 15: "恶人谷",
}

NOTIFIED_FILE = Path(__file__).with_name("cyg_notified.json")


def _notified_lock_path() -> Path:
    """与 NOTIFIED_FILE 同目录，便于测试中替换 NOTIFIED_FILE 后锁仍成对。"""
    p = NOTIFIED_FILE
    return p.parent / f"{p.name}.lock"


@contextmanager
def _notified_lock():
    """跨进程互斥，保护 load / reserve / save 已通知集合。"""
    lock_path = _notified_lock_path()
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        import msvcrt

        fh = open(lock_path, "a+b")
        try:
            fh.seek(0)
            if fh.read(1) == b"":
                fh.seek(0)
                fh.write(b"\x00")
                fh.flush()
            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_LOCK, 1)
            yield
        finally:
            try:
                fh.seek(0)
                msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
            except OSError:
                pass
            fh.close()
    else:
        import fcntl

        fh = open(lock_path, "a+", encoding="utf-8")
        try:
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
            yield
        finally:
            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
            fh.close()


def try_reserve_notified_serial(serial_num: str, mem: set[str]) -> bool:
    """在锁内读盘并尝试占位。若 serial 已在任意实例持久化过则返回 False；成功占位返回 True。"""
    sn = (serial_num or "").strip()
    if not sn:
        return False
    try:
        with _notified_lock():
            disk = load_notified()
            if sn in disk:
                mem.add(sn)
                return False
            disk.add(sn)
            save_notified(disk)
            mem.add(sn)
            return True
    except OSError as exc:
        log(f"[警告] notified 文件锁不可用，降级为仅内存去重: {exc}")
        if sn in mem:
            return False
        mem.add(sn)
        save_notified(mem)
        return True


def _random_ua() -> str:
    import random
    major = random.randint(120, 136)
    build = random.randint(1000, 9999)
    return (
        f"Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        f"AppleWebKit/537.36 (KHTML, like Gecko) "
        f"Chrome/{major}.0.{build}.0 Safari/537.36"
    )


def load_notified() -> set[str]:
    try:
        with open(NOTIFIED_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        return set(data) if isinstance(data, list) else set()
    except Exception:
        return set()


def save_notified(notified: set[str]):
    # 只保留最近500条, 防止文件无限增长
    items = sorted(notified)[-500:]
    try:
        with open(NOTIFIED_FILE, "w", encoding="utf-8") as f:
            json.dump(items, f)
    except Exception:
        pass


def load_config(path: Path) -> dict:
    if path.exists():
        with open(path, "r", encoding="utf-8") as f:
            cfg = json.load(f)
        for k, v in DEFAULT_CONFIG.items():
            cfg.setdefault(k, v)
        return cfg
    with open(path, "w", encoding="utf-8") as f:
        json.dump(DEFAULT_CONFIG, f, ensure_ascii=False, indent=2)
    log(f"已生成默认配置: {path}")
    return dict(DEFAULT_CONFIG)


def _proxy_log_label(proxy: str | None) -> str:
    if not proxy:
        return "无"
    if "@" in proxy:
        return "已设置(凭证已隐藏)"
    return proxy


def _resolve_proxy(cfg: dict, *, rotate: bool = False) -> str | None:
    """返回 httpx 可用的代理 URL。proxies 多地址时在 rotate=True 下按轮递增轮换。"""
    global _PROXY_ROTATE_INDEX
    single = (cfg.get("proxy") or "").strip()
    if single:
        return single
    plist = cfg.get("proxies")
    if isinstance(plist, list):
        urls = [str(u).strip() for u in plist if str(u).strip()]
        if urls:
            if rotate:
                u = urls[_PROXY_ROTATE_INDEX % len(urls)]
                _PROXY_ROTATE_INDEX += 1
                return u
            return urls[0]
    return (os.environ.get("HTTPS_PROXY") or os.environ.get("HTTP_PROXY") or "").strip() or None


def _bump_proxy_index_for_rate_limit(cfg: dict | None, status_code: int) -> None:
    """403/429 时增加轮换索引，仅多代理池生效；本轮 Client 不变，下轮 run 选下一代理。"""
    if not cfg or not cfg.get("rotate_proxy_on_rate_limit"):
        return
    if (cfg.get("proxy") or "").strip():
        return
    plist = cfg.get("proxies")
    if not isinstance(plist, list):
        return
    urls = [str(u).strip() for u in plist if str(u).strip()]
    if len(urls) <= 1:
        return
    global _PROXY_ROTATE_INDEX
    _PROXY_ROTATE_INDEX += 1
    log(f"因 HTTP {status_code} 切换下一代理槽位（下轮监控生效，本轮仍使用当前连接）")


def _browser_headers() -> dict[str, str]:
    return {
        "User-Agent": _random_ua(),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        "Accept-Encoding": "gzip, deflate",
        "Referer": DEFAULT_LIST_URL,
        "Cache-Control": "max-age=0",
    }


def _make_client(
    headers: dict[str, str] | None = None,
    proxy: str | None = None,
) -> httpx.Client:
    kw: dict = {
        "headers": headers or _browser_headers(),
        "follow_redirects": True,
        "timeout": httpx.Timeout(30.0, connect=10.0),
        "transport": httpx.HTTPTransport(retries=2),
    }
    if proxy:
        kw["proxy"] = proxy
    return httpx.Client(**kw)


def _make_client_from_cfg(cfg: dict) -> httpx.Client:
    return _make_client(
        headers=_browser_headers(),
        proxy=_resolve_proxy(cfg, rotate=False),
    )


def _playwright_context_options(
    cfg: dict,
    ua: str,
    proxy_override: str | None = None,
) -> dict[str, Any]:
    """proxy_override 传入本轮与 httpx 相同的出口；未传则按配置解析（测试命令等）。"""
    kw: dict[str, Any] = {
        "user_agent": ua,
        "viewport": {"width": 1280, "height": 720},
        "locale": "zh-CN",
    }
    proxy = (
        proxy_override
        if proxy_override is not None
        else _resolve_proxy(cfg, rotate=False)
    )
    if proxy:
        srv = (
            proxy
            if proxy.startswith(("http://", "https://", "socks5://"))
            else f"http://{proxy}"
        )
        kw["proxy"] = {"server": srv}
    return kw


def _chromium_launch_kwargs(cfg: dict) -> dict[str, Any]:
    """降低无头被识别概率；可在配置 browser_launch_args 追加字符串。"""
    headless = bool(cfg.get("browser_headless", True))
    # Linux 云服务器常无图形环境；若误配为有头模式，自动回退为无头避免启动失败。
    if (
        not headless
        and sys.platform.startswith("linux")
        and not os.environ.get("DISPLAY")
    ):
        log("检测到 Linux 无 DISPLAY，浏览器模式自动切换为 headless=true")
        headless = True
    out: dict[str, Any] = {"headless": headless}
    args = ["--disable-blink-features=AutomationControlled"]
    extra = cfg.get("browser_launch_args")
    if isinstance(extra, list):
        args.extend(str(x) for x in extra if x)
    out["args"] = args
    return out


def _playwright_fetch_html(page: Any, url: str, cfg: dict) -> str:
    timeout = int(cfg.get("browser_timeout_ms") or 90000)
    last_err: BaseException | None = None
    for attempt in range(3):
        try:
            # 先 domcontentloaded，再等具体节点；仅用 load 时列表 JS 常未执行完会得到 0 条
            page.goto(url, wait_until="domcontentloaded", timeout=timeout)
            if "char_detail" in url:
                try:
                    page.wait_for_function(
                        "() => document.documentElement.innerHTML.includes('charObj')",
                        timeout=min(25000, timeout),
                    )
                except Exception:
                    page.wait_for_timeout(3000)
            elif "goods/public" in url:
                try:
                    page.wait_for_selector(
                        "li.role-item",
                        timeout=min(60000, timeout),
                        state="attached",
                    )
                except Exception:
                    try:
                        page.wait_for_function(
                            "() => document.documentElement.innerHTML.includes('role-item')",
                            timeout=20000,
                        )
                    except Exception:
                        pass
                    page.wait_for_timeout(5000)
                # 再等网络安静一些，避免价格/区服未刷完
                try:
                    page.wait_for_load_state("networkidle", timeout=15000)
                except Exception:
                    page.wait_for_timeout(2000)
            else:
                page.wait_for_timeout(2000)
            html = page.content()
            if "goods/public" in url and "role-item" not in html:
                log(
                    "提示: 列表页未出现 role-item（可能被拦无头/需登录）。"
                    "可试 browser_headless=false 或改用 httpx+代理。"
                )
            return html
        except BaseException as exc:
            last_err = exc
            log(f"浏览器打开页面失败 ({attempt + 1}/3): {exc}")
            time.sleep(2.0 + attempt * 2.0)
    raise RuntimeError(f"浏览器加载失败: {url}: {last_err!r}")


def _fetch_html_unified(
    cfg: dict,
    client: httpx.Client,
    pw_page: Any,
    url: str,
) -> str:
    """列表/详情 HTML：use_browser 时用 Playwright，否则 httpx + 滑块重试。"""
    if cfg.get("use_browser") and pw_page is not None:
        return _playwright_fetch_html(pw_page, url, cfg)
    if cfg.get("use_browser") and pw_page is None:
        log("警告: use_browser=true 但未注入浏览器页面对象，改用 httpx")
    resp = fetch_with_retry(client, url, cfg=cfg)
    return resp.text


class ListItem:
    __slots__ = (
        "serial_num", "name", "price", "equip_score",
        "xiulian_score", "jinjie_score", "list_time",
        "detail_url", "remaining_seconds", "word_id",
    )
    def __init__(self):
        self.serial_num: str = ""
        self.name: str = ""
        self.price: int = 0
        self.equip_score: int = 0
        self.xiulian_score: int = 0
        self.jinjie_score: int = 0
        self.list_time: datetime | None = None
        self.detail_url: str = ""
        self.remaining_seconds: int = 0
        self.word_id: int = 0


class DetailInfo:
    __slots__ = (
        "equip_score", "yuan_bao", "bind_yuan_bao", "piao",
        "qian_level", "kun_level", "gem_score",
        "max_pet_fusion", "max_pet_fusion_name", "server_info", "price",
        "level", "menpai", "xiulian_score", "jinjie_score",
        "xinfa_score", "permanent_mounts",
    )
    def __init__(self):
        self.equip_score: int = 0
        self.yuan_bao: int = 0
        self.bind_yuan_bao: int = 0
        self.piao: int = 0
        self.qian_level: int = 0
        self.kun_level: int = 0
        self.gem_score: int = 0
        self.max_pet_fusion: int = 0
        self.max_pet_fusion_name: str = ""
        self.server_info: str = ""
        self.price: int = 0
        self.level: int = 0
        self.menpai: str = ""
        self.xiulian_score: int = 0
        self.jinjie_score: int = 0
        self.xinfa_score: int = 0
        self.permanent_mounts: list[str] = []


_ITEM_RE = re.compile(r'<li\s+class="role-item[^"]*">(.*?)</li>', re.DOTALL)
_SERIAL_RE = re.compile(r'serial_num=(\d+)')
_NAME_RE = re.compile(r'<span\s+class="name">([^<]+)</span>')
_PRICE_RE = re.compile(r'<p\s+class="price">[￥¥]?([\d,]+)</p>')
_EQUIP_RE = re.compile(r'装备评分：<b>(\d+)</b>')
_XIULIAN_RE = re.compile(r'修炼评分：<b>(\d+)</b>')
_JINJIE_RE = re.compile(r'进阶评分：<b>(\d+)</b>')
_SECOND_RE = re.compile(r'data-second="(\d+)"')
_WORDID_RE = re.compile(r'data-wordId="(\d+)"')
_ICON_LIST_RE = re.compile(r'<div class="icon-list"[^>]*>(.*?)</div>', re.DOTALL)
_ICON_FILLED_RE = re.compile(r'<span class="icon icon-\d+">')


def parse_list_time(serial_num: str) -> datetime | None:
    """从 serial_num 前缀解析上架时间。位数变长时前 14 位可能不是合法 YYYYMMDDHHMMSS，需回退到 13 位。"""
    if len(serial_num) < 13:
        return None
    for n in (14, 13):
        if len(serial_num) < n:
            continue
        try:
            return datetime.strptime(serial_num[:n], "%Y%m%d%H%M%S")
        except ValueError:
            continue
    return None


def parse_listing_page(html: str) -> list[ListItem]:
    items: list[ListItem] = []
    for m in _ITEM_RE.finditer(html):
        block = m.group(1)
        item = ListItem()
        sm = _SERIAL_RE.search(block)
        if not sm:
            continue
        item.serial_num = sm.group(1)
        item.detail_url = f"{BASE_URL}/goods/char_detail?serial_num={item.serial_num}"
        nm = _NAME_RE.search(block)
        item.name = nm.group(1).strip() if nm else "未知"
        pm = _PRICE_RE.search(block)
        item.price = int(pm.group(1).replace(",", "")) if pm else 0
        em = _EQUIP_RE.search(block)
        item.equip_score = int(em.group(1)) if em else 0
        xm = _XIULIAN_RE.search(block)
        item.xiulian_score = int(xm.group(1)) if xm else 0
        jm = _JINJIE_RE.search(block)
        item.jinjie_score = int(jm.group(1)) if jm else 0
        sec = _SECOND_RE.search(block)
        item.remaining_seconds = int(sec.group(1)) if sec else 0
        wid = _WORDID_RE.search(block)
        item.word_id = int(wid.group(1)) if wid else 0
        item.list_time = parse_list_time(item.serial_num)
        items.append(item)
    return items


def _parse_stove_levels(html: str) -> tuple[int, int]:
    m = re.search(
        r'<script type="text/tabs" id="tab_9">(.*?)</script>',
        html, re.DOTALL,
    )
    if not m:
        return 0, 0
    tab9 = m.group(1)
    sections = re.split(r'<div class="tab-cont-item stove">', tab9)
    results: list[int] = []
    for sec in sections[1:3]:
        icon_lists = _ICON_LIST_RE.findall(sec)
        full_levels = 0
        for lv_idx, il_html in enumerate(icon_lists):
            expected = lv_idx + 1
            filled = len(_ICON_FILLED_RE.findall(il_html))
            if filled >= expected:
                full_levels += 1
            else:
                break
        results.append(full_levels)
    qian = results[0] if len(results) > 0 else 0
    kun = results[1] if len(results) > 1 else 0
    return qian, kun


def parse_detail_page(html: str) -> DetailInfo | None:
    info = DetailInfo()
    idx = html.find("var charObj")
    if idx < 0:
        return None
    start = html.find("{", idx)
    if start < 0:
        return None
    depth = 0
    end = -1
    for i in range(start, min(start + 600_000, len(html))):
        ch = html[i]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                end = i + 1
                break
    if end < 0:
        return None
    try:
        obj = json.loads(html[start:end])
    except json.JSONDecodeError:
        return None

    info.equip_score = obj.get("equipScore", 0)
    info.level = obj.get("level", 0)
    info.menpai = MENPAI_MAP.get(obj.get("menpai", -1), str(obj.get("menpai", "")))
    info.xiulian_score = obj.get("xiuLianScore", 0)
    info.jinjie_score = obj.get("upgradeScore", 0)
    info.xinfa_score = obj.get("xinFaScore", 0)

    # 从 HTML 取元宝（JSON 字段不一定准）
    # "所有元宝" = 不绑定元宝，"绑定元宝" = 绑定元宝
    _yb_m = re.search(r'所有元宝：<span class="span">(\d+)</span>', html)
    _byb_m = re.search(r'绑定元宝：<span class="span">(\d+)</span>', html)
    info.yuan_bao = int(_yb_m.group(1)) if _yb_m else 0
    info.bind_yuan_bao = int(_byb_m.group(1)) if _byb_m else 0

    piao_total = 0
    items_data = obj.get("items", {})
    common_items = items_data.get("commonItem", {})
    if isinstance(common_items, dict):
        for _pos, ci in common_items.items():
            if isinstance(ci, dict) and "元宝票" in ci.get("name", ""):
                desc = ci.get("desc", "")
                clean = re.sub(r"#[bBrRwWgGyY]|#[cC][0-9a-fA-F]{6}", "", desc)
                fm = re.search(r"面额为(\d+)", clean)
                face = int(fm.group(1)) if fm else 0
                piao_total += face * ci.get("num", 0)
    info.piao = piao_total

    info.gem_score = obj.get("gemXiuLianScore", 0)

    zs_m = re.search(
        r'id="zhenshouBox"(.*?)(?=id="yushouBox"|id="yuandanBox"'
        r'|id="huanlingBox"|</script>)',
        html, re.DOTALL,
    )
    if zs_m:
        zs_html = zs_m.group(1)
        fusions = [
            int(v) for v in
            re.findall(r'融合度：<span class="span">(\d+)</span>', zs_html)
        ]
        # 从 HTML 提取珍兽名（"8级变异\n邪灵" → "8级变异 邪灵"）
        pet_names = [
            " ".join(s.split())
            for s in re.findall(r'<span class="high-light">\s*(.*?)\s*</span>', zs_html, re.DOTALL)
        ]
        if fusions:
            max_idx = max(range(len(fusions)), key=lambda i: fusions[i])
            info.max_pet_fusion = fusions[max_idx]
            info.max_pet_fusion_name = (
                pet_names[max_idx] if max_idx < len(pet_names) else "?"
            )

    info.qian_level, info.kun_level = _parse_stove_levels(html)

    rides = obj.get("tujianInfo", {}).get("playerExRideInfo", [])
    info.permanent_mounts = [
        r["name"] for r in rides
        if isinstance(r, dict) and not r.get("useTimeDesc")
    ]

    pm = re.search(r'ui-money-color">[￥¥]?([\d,]+)', html)
    if pm:
        info.price = int(pm.group(1).replace(",", ""))

    sm = re.search(r'所在区服：([^<]+)', html)
    if sm:
        info.server_info = (
            sm.group(1).replace("&nbsp;", " ").replace("&#38;", "&").strip()
        )

    return info


def _fmt(n: int | float) -> str:
    if isinstance(n, float):
        return f"{n:.1f}"
    if abs(n) >= 10000:
        w = n / 10000
        return f"{w:g}W" if w == int(w) else f"{w:.1f}W"
    return str(n)


def _range_check(val, lo, hi, name: str) -> str | None:
    if lo <= val <= hi:
        return None
    return f"{name}={_fmt(val)}不在{_fmt(lo)}-{_fmt(hi)}"


def check_conditions(
    item: ListItem, detail: DetailInfo | None,
) -> tuple[list[str], list[str]]:
    matched: list[str] = []
    rejects: list[str] = []
    price = item.price
    escore = item.equip_score

    within_5min = False
    if item.list_time:
        age = datetime.now() - item.list_time
        if timedelta() <= age <= timedelta(minutes=5):
            within_5min = True
        else:
            rejects.append(
                f"先决条件✗ 上架已{int(age.total_seconds()//60)}分钟>5分钟, 跳过条件1-6"
            )
    else:
        rejects.append("先决条件✗ 无法解析上架时间, 跳过条件1-6")

    if not within_5min:
        return matched, rejects

    fails1 = [r for r in [
        _range_check(price, 100, 101, "价格"),
        _range_check(escore, 100_000, 250_000, "装备"),
    ] if r]
    if not fails1:
        matched.append("条件1: 价格100-101/装备10W-25W")
    else:
        rejects.append(f"条件1✗ {'; '.join(fails1)}")

    if detail is None:
        rejects.append("条件2-6✗ 详情获取失败")
        return matched, rejects

    fails2 = [r for r in [
        _range_check(price, 100, 500, "价格"),
        _range_check(escore, 5000, 300_000, "装备"),
        None if detail.qian_level >= 5 else f"体力鼎={detail.qian_level}<5",
    ] if r]
    if not fails2:
        matched.append(f"条件2: 体力鼎{detail.qian_level}级")
    else:
        rejects.append(f"条件2✗ {'; '.join(fails2)}")

    fails3 = [r for r in [
        _range_check(price, 100, 500, "价格"),
        _range_check(escore, 5000, 300_000, "装备"),
        None if detail.kun_level >= 5 else f"属性鼎={detail.kun_level}<5",
    ] if r]
    if not fails3:
        matched.append(f"条件3: 属性鼎{detail.kun_level}级")
    else:
        rejects.append(f"条件3✗ {'; '.join(fails3)}")

    piao = detail.piao
    currency_value = (detail.yuan_bao + piao) / 42.5
    if price > 0 and currency_value > price:
        matched.append(
            f"条件4: ({detail.yuan_bao}+{piao})/42.5={currency_value:.0f}>{price}"
        )
    else:
        rejects.append(
            f"条件4✗ ({detail.yuan_bao}+{piao})/42.5={currency_value:.0f}≤{price}"
        )

    fails5 = [r for r in [
        _range_check(price, 100, 300, "价格"),
        _range_check(escore, 3000, 250_000, "装备"),
        None if detail.max_pet_fusion >= 10
        else f"珍兽最高融合={detail.max_pet_fusion}<10",
    ] if r]
    if not fails5:
        matched.append(f"条件5: 珍兽融合{detail.max_pet_fusion}({detail.max_pet_fusion_name})")
    else:
        rejects.append(f"条件5✗ {'; '.join(fails5)}")

    fails6 = [r for r in [
        _range_check(price, 100, 200, "价格"),
        _range_check(escore, 3000, 200_000, "装备"),
        _range_check(detail.gem_score, 350, 1000, "宝石"),
    ] if r]
    if not fails6:
        matched.append(f"条件6: 宝石评分{detail.gem_score}")
    else:
        rejects.append(f"条件6✗ {'; '.join(fails6)}")

    return matched, rejects


def needs_detail(item: ListItem) -> bool:
    p = item.price
    e = item.equip_score
    if 100 <= p <= 101 and 100_000 <= e <= 250_000:
        return True
    if 100 <= p <= 500 and 5000 <= e <= 300_000:
        return True
    if p <= 100_000:
        return True
    if 100 <= p <= 300 and 3000 <= e <= 250_000:
        return True
    if 100 <= p <= 200 and 3000 <= e <= 200_000:
        return True
    return False


def _retry_after_seconds(resp: httpx.Response, cap: int = 120) -> int | None:
    raw = resp.headers.get("Retry-After")
    if raw is None:
        return None
    try:
        sec = int(str(raw).strip())
        return min(max(sec, 1), cap)
    except ValueError:
        return None


def _backoff_rate_limited(resp: httpx.Response, attempt: int, code: int) -> None:
    ra = _retry_after_seconds(resp)
    if ra is not None:
        log(f"收到 HTTP {code} Retry-After={ra}s，等待...")
        time.sleep(ra)
        return
    wait = min(10 * (attempt + 1), 120)
    log(f"收到 HTTP {code} (第{attempt+1}次)，等待 {wait}s 后重试...")
    time.sleep(wait)


# 单次 fetch 内滑块最多尝试轮数（与外层 403 重试独立，避免 10 次快速打满风控）
_MAX_CAPTCHA_SOLVE_ROUNDS = 20

_SEQID_PATTERNS = (
    re.compile(r'var\s+seqid\s*=\s*"([^"]+)"'),
    re.compile(r"seqid\s*=\s*['\"]([^'\"]+)['\"]"),
)


def _extract_seqid(html: str) -> str | None:
    for pat in _SEQID_PATTERNS:
        m = pat.search(html)
        if m:
            return m.group(1)
    return None


def fetch_with_retry(
    client: httpx.Client,
    url: str,
    retries: int = 10,
    cfg: dict | None = None,
) -> httpx.Response:
    """带重试的 GET。滑块在内层循环中处理并带退避；403/429/502/503 与 Retry-After 退避。"""
    for attempt in range(retries):
        try:
            resp = client.get(url)

            captcha_round = 0
            while (
                "https://ssl.captcha.qq.com/TCaptcha.js" in resp.text
                and captcha_round < _MAX_CAPTCHA_SOLVE_ROUNDS
            ):
                captcha_round += 1
                log(f"触发滑块验证 ({captcha_round}/{_MAX_CAPTCHA_SOLVE_ROUNDS})")
                t = TDC(client, client.headers["User-Agent"], url)
                try:
                    captcha_result = t.verify()
                except Exception as exc:
                    log(f"滑块计算异常: {exc}")
                    time.sleep(random.uniform(5.0, 10.0))
                    resp = client.get(url)
                    continue

                seq_id = _extract_seqid(resp.text)
                if not seq_id:
                    log("页面中未找到 seqid，无法提交 WafCaptcha，稍后重试")
                    time.sleep(random.uniform(4.0, 8.0))
                    resp = client.get(url)
                    continue

                captcha_result.append(seq_id)
                data = "\n".join(captcha_result)
                waf = client.post(
                    "http://tl.cyg.changyou.com/WafCaptcha",
                    content=data,
                    headers={
                        "Content-Type": "text/plain;charset=UTF-8",
                        "Referer": url,
                        "Origin": "http://tl.cyg.changyou.com",
                    },
                )
                if waf.status_code == 200:
                    log("WafCaptcha 提交成功，等待后重新请求页面")
                    time.sleep(random.uniform(1.2, 3.0))
                else:
                    snippet = (waf.text or "")[:400].replace("\n", " ")
                    log(
                        f"WafCaptcha 失败 HTTP {waf.status_code}，"
                        f"退避后重试… 响应摘要: {snippet}"
                    )
                    time.sleep(random.uniform(8.0, 16.0))

                resp = client.get(url)

            if "https://ssl.captcha.qq.com/TCaptcha.js" in resp.text:
                raise RuntimeError(
                    f"滑块验证已超过 {_MAX_CAPTCHA_SOLVE_ROUNDS} 轮仍未通过: {url}"
                )

            if resp.status_code in (403, 429, 502, 503):
                if resp.status_code in (403, 429):
                    _bump_proxy_index_for_rate_limit(cfg, resp.status_code)
                _backoff_rate_limited(resp, attempt, resp.status_code)
                continue
            resp.raise_for_status()
            return resp
        except httpx.HTTPStatusError:
            raise
        except RuntimeError:
            # 含滑块超限等明确失败，不再占用外层重试
            raise
        except Exception:
            if attempt >= retries - 1:
                raise
            time.sleep(2)
    raise RuntimeError(f"请求失败，已重试 {retries} 次: {url}")


def send_dingtalk(
    client: httpx.Client, webhook_url: str, title: str, text: str,
) -> tuple[bool, str]:
    clean = text.replace("### ", "").replace("**", "").replace("- ", "  ")
    payload = {
        "msgtype": "text",
        "text": {"content": f"{title}\n{clean}"},
    }
    try:
        resp = client.post(webhook_url, json=payload, timeout=10)
        result = resp.json()
        ok = result.get("errcode", -1) == 0
        return ok, result.get("errmsg", str(result))
    except Exception as exc:
        return False, str(exc)


def build_detail_text(sn: str, detail: DetailInfo) -> str:
    list_time = parse_list_time(sn)
    lt = list_time.strftime("%Y-%m-%d %H:%M:%S") if list_time else "未知"
    mounts = "、".join(detail.permanent_mounts) if detail.permanent_mounts else "无"
    p = detail.price
    e = detail.equip_score
    cv = (detail.yuan_bao + detail.piao) / 42.5
    detail_url = f"{BASE_URL}/goods/char_detail?serial_num={sn}"

    def _io(v, lo, hi):
        return "∈" if lo <= v <= hi else "∉"

    def _yn(b):
        return "✓" if b else "✗"

    lines = [
        f"[详情] {detail_url}",
        f"===================详情=======================",
        f"  门派: {detail.menpai}  等级: {detail.level}",
        f"  价格: {p} 元",
        f"  装备评分: {e}",
        f"  宝石评分(修炼): {detail.gem_score}",
        f"  体力鼎(满品数): {detail.qian_level}",
        f"  属性鼎(满品数): {detail.kun_level}",
        f"  珍兽最高融合: {detail.max_pet_fusion}({detail.max_pet_fusion_name})",
        f"  不绑元宝: {detail.yuan_bao}  (绑定: {detail.bind_yuan_bao})",
        f"  元宝票: {detail.piao}",
        f"  (不绑元宝{detail.yuan_bao}+票{detail.piao})/42.5={cv:.1f}"
        f"  {'>' if cv > p else '≤'} 价格{p}",
        f"  永久坐骑: {mounts}",
        f"  上架时间: {lt}",
        f"  区服: {detail.server_info[:60]}",
        f"  ---- 筛选条件逐项 ----",
        f"  条件1: 价格{p}{_io(p,100,101)}[100,101]"
        f"  装备{_fmt(e)}{_io(e,100000,250000)}[10W,25W]"
        f"  → {_yn(100<=p<=101 and 100000<=e<=250000)}",
        f"  条件2: 价格{p}{_io(p,100,500)}[100,500]"
        f"  装备{_fmt(e)}{_io(e,5000,300000)}[5000,30W]"
        f"  体力鼎{detail.qian_level}{'≥' if detail.qian_level>=5 else '<'}5"
        f"  → {_yn(100<=p<=500 and 5000<=e<=300000 and detail.qian_level>=5)}",
        f"  条件3: 价格{p}{_io(p,100,500)}[100,500]"
        f"  装备{_fmt(e)}{_io(e,5000,300000)}[5000,30W]"
        f"  属性鼎{detail.kun_level}{'≥' if detail.kun_level>=5 else '<'}5"
        f"  → {_yn(100<=p<=500 and 5000<=e<=300000 and detail.kun_level>=5)}",
        f"  条件4: ({detail.yuan_bao}+{detail.piao})/42.5={cv:.1f}"
        f"  {'>' if cv>p else '≤'} {p}"
        f"  → {_yn(p>0 and cv>p)}",
        f"  条件5: 价格{p}{_io(p,100,300)}[100,300]"
        f"  装备{_fmt(e)}{_io(e,3000,250000)}[3000,25W]"
        f"  融合{detail.max_pet_fusion}{'≥' if detail.max_pet_fusion>=10 else '<'}10"
        f"  → {_yn(100<=p<=300 and 3000<=e<=250000 and detail.max_pet_fusion>=10)}",
        f"  条件6: 价格{p}{_io(p,100,200)}[100,200]"
        f"  装备{_fmt(e)}{_io(e,3000,200000)}[3000,20W]"
        f"  宝石{detail.gem_score}{_io(detail.gem_score,350,1000)}[350,1000]"
        f"  → {_yn(100<=p<=200 and 3000<=e<=200000 and 350<=detail.gem_score<=1000)}",
        "=" * 46,
    ]
    return "\n".join(lines)


def build_dd_message(item: ListItem, detail: DetailInfo | None, matched: list[str]) -> str:
    now_str = datetime.now().strftime("%H:%M:%S")
    menpai = detail.menpai if detail else item.name.split()[0]
    mounts = (
        "、".join(detail.permanent_mounts)
        if detail and detail.permanent_mounts else "无"
    )
    list_time = (
        item.list_time.strftime("%Y-%m-%dT%H:%M:%S")
        if item.list_time else "未知"
    )
    lines = [
        "【新账号上架通知】",
        f"符合条件: {', '.join(matched)}",
        "",
        f"商品链接: {item.detail_url}",
        "",
        f"  门派: {menpai}",
        f"  价格: {item.price} 元",
        f"  装备评分: {item.equip_score}",
    ]
    if detail:
        lines.extend([
            f"  宝石评分: {detail.gem_score}",
            f"  体力鼎: {detail.qian_level}",
            f"  属性鼎: {detail.kun_level}",
            f"  珍兽融合: {detail.max_pet_fusion}({detail.max_pet_fusion_name})",
            f"  不绑元宝: {detail.yuan_bao}",
            f"  永久坐骑: {mounts}",
        ])
    lines.extend([
        f"  上架时间: {list_time}",
        f"  发现时间: {now_str}",
    ])
    return "\n".join(lines)


def log(msg: str):
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}", flush=True)


def _compute_safe_interval(cfg: dict, raw_interval: float) -> float:
    """根据时效目标与风控边界约束轮询间隔。"""
    target = max(1.0, float(cfg.get("target_discovery_sec", 90)))
    reserve = max(0.0, float(cfg.get("cycle_reserve_sec", 20)))
    min_interval = max(1.0, float(cfg.get("min_interval_sec", 45)))
    max_interval = max(min_interval, float(cfg.get("max_interval_sec", 75)))
    target_cap = max(min_interval, target - reserve)
    max_interval = min(max_interval, target_cap)

    if raw_interval <= 0:
        log(f"策略调整: interval<=0，采用安全间隔 {max_interval}s")
        return max_interval
    if raw_interval < min_interval:
        log(f"策略调整: interval={raw_interval}s 过快，提升到 {min_interval}s")
        return min_interval
    if raw_interval > max_interval:
        log(f"策略调整: interval={raw_interval}s 过慢，压缩到 {max_interval}s")
        return max_interval
    return raw_interval


def _compute_sleep_seconds(interval: float, jitter: float) -> float:
    if interval <= 0:
        return 0.0
    if jitter > 0:
        low = interval * (1.0 - jitter)
        high = interval * (1.0 + jitter)
        return random.uniform(low, high)
    return interval


def _elapsed_seconds_from_listing(item: ListItem) -> int | None:
    if not item.list_time:
        return None
    elapsed = datetime.now() - item.list_time
    return max(0, int(elapsed.total_seconds()))


def _is_within_notify_age(item: ListItem, cfg: dict) -> bool:
    """是否仍在允许推送的时效窗口内。"""
    elapsed = _elapsed_seconds_from_listing(item)
    if elapsed is None:
        return False
    max_age = int(cfg.get("max_notify_age_sec", cfg.get("target_discovery_sec", 90)) or 90)
    return elapsed <= max_age


def _build_to_check(
    all_items: list[ListItem],
    notified: set[str],
    fresh_window_sec: int,
) -> list[ListItem]:
    out: list[ListItem] = []
    seen: set[str] = set()
    ordered_items = sorted(
        all_items,
        key=lambda x: x.list_time or datetime.min,
        reverse=True,
    )
    for item in ordered_items:
        sn = item.serial_num
        if not sn or sn in notified or sn in seen:
            continue
        if item.list_time is None:
            continue
        age_sec = (datetime.now() - item.list_time).total_seconds()
        if age_sec > fresh_window_sec:
            # 已按上架时间倒序，遇到超窗后后续只会更旧，可直接截断
            break
        if not needs_detail(item):
            continue
        seen.add(sn)
        out.append(item)
    return out


def run(cfg: dict):
    url = cfg["url"]
    interval = _compute_safe_interval(cfg, float(cfg["interval"]))
    max_pages = cfg["max_pages"]
    detail_threads = cfg.get("detail_threads", 3)
    dingtalk_url = cfg["dingtalk_url"]
    verbose = cfg["verbose"]
    jitter = max(0.0, float(cfg.get("interval_jitter_ratio", 0.0)))
    page_delay_sec = float(cfg.get("page_delay_sec", 0.0))
    dmin = float(cfg.get("detail_delay_min_sec", 0.0))
    dmax = float(cfg.get("detail_delay_max_sec", 0.0))
    if dmax < dmin:
        dmin, dmax = dmax, dmin
    rotate_on_rl = bool(cfg.get("rotate_proxy_on_rate_limit"))
    use_browser = bool(cfg.get("use_browser"))
    notified = load_notified()
    log(f"已加载 {len(notified)} 条历史推送记录")

    sync_playwright = None
    if use_browser:
        try:
            from playwright.sync_api import sync_playwright as _spw  # noqa: PLC0415

            sync_playwright = _spw
        except ImportError:
            log("浏览器模式需要: pip install playwright && playwright install chromium")
            return

    jitter_note = f" 抖动±{int(jitter * 100)}%" if jitter > 0 else " 无抖动"
    interval_note = "连续刷新(间隔0)" if interval <= 0 else f"间隔{interval}秒"
    mode_note = "浏览器(Playwright)常驻" if use_browser else "httpx"
    log(
        f"监控启动 {interval_note}{jitter_note}"
        f" 页数{max_pages} 详情线程{detail_threads}"
        f" 翻页间隔{page_delay_sec}s"
        f" 详情间隔{dmin}~{dmax}s"
        f" 限流换代理槽位{'开' if rotate_on_rl else '关'}"
        f" 抓取{mode_note}"
        f" 详细日志{'开' if verbose else '关'}"
    )
    log(f"URL: {url}")

    if use_browser:
        assert sync_playwright is not None
        _run_monitor_browser(
            cfg,
            sync_playwright,
            url,
            interval,
            jitter,
            max_pages,
            detail_threads,
            dingtalk_url,
            verbose,
            notified,
            page_delay_sec,
        )
    else:
        prev_cycle_seen: set[str] = set()
        while True:
            proxy = _resolve_proxy(cfg, rotate=True)
            log(f"本轮代理: {_proxy_log_label(proxy)}")
            headers = _browser_headers()
            with _make_client(headers=headers, proxy=proxy) as client:
                try:
                    _cycle(
                        client,
                        url,
                        max_pages,
                        detail_threads,
                        dingtalk_url,
                        verbose,
                        notified,
                        cfg,
                        page_delay_sec=page_delay_sec,
                        prev_cycle_seen=prev_cycle_seen,
                    )
                except Exception as exc:
                    log(f"[错误] {exc}")
                client.cookies.clear()
            if interval > 0:
                sleep_sec = _compute_sleep_seconds(interval, jitter)
                time.sleep(sleep_sec)


def _run_monitor_browser(
    cfg: dict,
    sync_playwright: Any,
    url: str,
    interval: float,
    jitter: float,
    max_pages: int,
    detail_threads: int,
    dingtalk_url: str,
    verbose: bool,
    notified: set[str],
    page_delay_sec: float,
) -> None:
    """Chromium 只启动一次；代理变化时仅重建 Context/Page。"""
    with sync_playwright() as p:
        browser = p.chromium.launch(**_chromium_launch_kwargs(cfg))
        last_proxy_tag: str | None = None
        context: Any = None
        pw_page: Any = None
        prev_cycle_seen: set[str] = set()
        try:
            while True:
                proxy = _resolve_proxy(cfg, rotate=True)
                log(f"本轮代理: {_proxy_log_label(proxy)}")
                headers = _browser_headers()
                tag = proxy or ""
                if context is None or tag != last_proxy_tag:
                    if pw_page is not None:
                        pw_page.close()
                    if context is not None:
                        context.close()
                    ctx_kw = _playwright_context_options(
                        cfg, headers["User-Agent"], proxy_override=proxy,
                    )
                    context = browser.new_context(**ctx_kw)
                    pw_page = context.new_page()
                    last_proxy_tag = tag
                    log("浏览器 Context 已就绪（代理变化时已重建）")

                with _make_client(headers=headers, proxy=proxy) as client:
                    try:
                        _cycle(
                            client,
                            url,
                            max_pages,
                            detail_threads,
                            dingtalk_url,
                            verbose,
                            notified,
                            cfg,
                            page_delay_sec=page_delay_sec,
                            pw_page=pw_page,
                            prev_cycle_seen=prev_cycle_seen,
                        )
                    except Exception as exc:
                        log(f"[错误] {exc}")
                    client.cookies.clear()

                if interval > 0:
                    sleep_sec = _compute_sleep_seconds(interval, jitter)
                    time.sleep(sleep_sec)
        finally:
            if pw_page is not None:
                pw_page.close()
            if context is not None:
                context.close()
            browser.close()

def _cycle(
    client: httpx.Client,
    url: str,
    max_pages: int,
    detail_threads: int,
    dingtalk_url: str,
    verbose: bool,
    notified: set[str],
    cfg: dict,
    page_delay_sec: float = 0.0,
    pw_page: Any | None = None,
    prev_cycle_seen: set[str] | None = None,
):
    # ── 获取多页列表 ──────────────────────────────────────────────
    all_items: list[ListItem] = []
    for page in range(1, max_pages + 1):
        if "page_num=" in url:
            page_url = re.sub(r'page_num=\d+', f'page_num={page}', url)
        elif "?" in url:
            page_url = f"{url}&page_num={page}"
        else:
            page_url = f"{url}?page_num={page}"
        try:
            html = _fetch_html_unified(cfg, client, pw_page, page_url)
            items = parse_listing_page(html)
            all_items.extend(items)
            if not items:
                break
        except Exception as exc:
            log(f"第{page}页获取失败(重试10次): {exc}")
            break
        if page < max_pages and page_delay_sec > 0:
            time.sleep(page_delay_sec)

    # ── 筛选需要取详情的商品（5分钟内 + 预过滤 + 去重 + 数量上限）──
    preferred_check_count = int(cfg.get("max_to_check_per_cycle", 5) or 5)
    fresh_window_sec = int(cfg.get("list_fresh_window_sec", 300) or 300)
    to_check = _build_to_check(all_items, notified, fresh_window_sec)
    priority_count = (
        min(preferred_check_count, len(to_check))
        if preferred_check_count > 0
        else len(to_check)
    )

    log(
        f"获取 {len(all_items)} 个商品 ({max_pages}页)，"
        f"待检查 {len(to_check)} 个(优先窗口{priority_count}，建议值{preferred_check_count}，"
        f"新鲜窗口{fresh_window_sec}s)"
    )

    # ── 单线程串行：每条详情获取后立即判定，命中即推送 ────────────
    notify_count = 0
    seen_this_cycle: set[str] = set()
    prev_seen = prev_cycle_seen if prev_cycle_seen is not None else set()
    for item in to_check:
        if item.serial_num in prev_seen:
            log(
                f"  遇到上一轮已识别商品 {item.serial_num}，"
                "判定后续更旧数据大概率已覆盖，提前结束本轮"
            )
            break

        seen_this_cycle.add(item.serial_num)
        lt = item.list_time.strftime("%H:%M:%S") if item.list_time else "?"
        try:
            html = _fetch_html_unified(cfg, client, pw_page, item.detail_url)
            detail = parse_detail_page(html)
            menpai = detail.menpai if detail else "?"
            log(f"  详情: {item.name} ￥{item.price} 装备{item.equip_score} 上架{lt} → {menpai}")
        except Exception as exc:
            log(f"  详情失败: {item.name} ￥{item.price} 上架{lt} → {exc}")
            detail = None

        if detail and verbose:
            print(build_detail_text(item.serial_num, detail), flush=True)

        matched, rejects = check_conditions(item, detail)
        if rejects and verbose:
            print("  不满足: " + " / ".join(rejects), flush=True)
        if not matched:
            continue
        if not try_reserve_notified_serial(item.serial_num, notified):
            log(
                f"  跳过推送: {item.serial_num} 已记录"
                "（本进程或其它实例已占位/推送）"
            )
            continue
        notify_count += 1
        menpai = detail.menpai if detail else "?"
        cond_text = ", ".join(matched)

        log(f"★匹配: {menpai} ￥{item.price} → {cond_text}")
        elapsed_sec = _elapsed_seconds_from_listing(item)
        if elapsed_sec is None:
            log("  上架→推送耗时: 未知(上架时间解析失败)")
        else:
            log(f"  上架→推送耗时: {elapsed_sec} 秒")
            target_age = int(cfg.get("target_discovery_sec", 90) or 90)
            if elapsed_sec > target_age:
                log(f"  时效提示: 已超过目标{target_age}秒，但仍执行推送以避免漏单")
        if detail:
            print(build_detail_text(item.serial_num, detail), flush=True)

        if dingtalk_url:
            dd_title = f"新账号上架: {menpai} ￥{item.price}"
            dd_body = build_dd_message(item, detail, matched)
            ok, msg = send_dingtalk(client, dingtalk_url, dd_title, dd_body)
            log(f"  → 钉钉{'成功' if ok else '失败: ' + msg}")

        d_lo = float(cfg.get("detail_delay_min_sec", 0.0))
        d_hi = float(cfg.get("detail_delay_max_sec", 0.0))
        if d_hi < d_lo:
            d_lo, d_hi = d_hi, d_lo
        if d_hi > 0:
            time.sleep(random.uniform(d_lo, d_hi))
        elif d_lo > 0:
            time.sleep(d_lo)

    if prev_cycle_seen is not None:
        prev_cycle_seen.clear()
        prev_cycle_seen.update(seen_this_cycle)

    log(f"本轮: 检查{len(to_check)} 通知{notify_count} 累计已通知{len(notified)}")

# def _cycle(
#     client: httpx.Client,
#     url: str,
#     max_pages: int,
#     detail_threads: int,
#     dingtalk_url: str,
#     verbose: bool,
#     notified: set[str],
# ):
#     from concurrent.futures import ThreadPoolExecutor, as_completed

#     # ── 获取多页列表 ──────────────────────────────────────────────
#     all_items: list[ListItem] = []
#     for page in range(1, max_pages + 1):
#         if "page_num=" in url:
#             page_url = re.sub(r'page_num=\d+', f'page_num={page}', url)
#         elif "?" in url:
#             page_url = f"{url}&page_num={page}"
#         else:
#             page_url = f"{url}?page_num={page}"
#         try:
#             resp = fetch_with_retry(client, page_url)
#             items = parse_listing_page(resp.text)
#             all_items.extend(items)
#             if not items:
#                 break
#         except Exception as exc:
#             log(f"第{page}页获取失败(重试10次): {exc}")
#             break

#     # ── 筛选需要取详情的商品（5分钟内 + 预过滤）─────────────────
#     to_check: list[ListItem] = []
#     for item in all_items:
#         if item.serial_num in notified:
#             continue
#         if item.list_time:
#             age = datetime.now() - item.list_time
#             if age > timedelta(minutes=5):
#                 continue
#         if not needs_detail(item):
#             continue
#         to_check.append(item)

#     log(f"获取 {len(all_items)} 个商品 ({max_pages}页)，5分钟内待检查 {len(to_check)} 个")

#     # ── 多线程并发获取详情 ────────────────────────────────────────
#     details: dict[str, DetailInfo | None] = {}

#     def _fetch_one(item: ListItem) -> tuple[str, DetailInfo | None]:
#         lt = item.list_time.strftime("%H:%M:%S") if item.list_time else "?"
#         try:
#             resp = fetch_with_retry(client, item.detail_url)
#             det = parse_detail_page(resp.text)
#             menpai = det.menpai if det else "?"
#             log(f"  详情: {item.name} ￥{item.price} 装备{item.equip_score} 上架{lt} → {menpai}")
#             return item.serial_num, det
#         except Exception as exc:
#             log(f"  详情失败: {item.name} ￥{item.price} 上架{lt} → {exc}")
#             return item.serial_num, None

#     workers = min(detail_threads, len(to_check)) if to_check else 1
#     with ThreadPoolExecutor(max_workers=workers) as pool:
#         futs = {pool.submit(_fetch_one, it): it for it in to_check}
#         for fut in as_completed(futs):
#             sn, det = fut.result()
#             details[sn] = det

    # ── 逐个检查条件 + 推送 ───────────────────────────────────────
    # notify_count = 0
    # for item in to_check:
    #     detail = details.get(item.serial_num)

    #     if detail and verbose:
    #         print(build_detail_text(item.serial_num, detail), flush=True)

    #     matched, rejects = check_conditions(item, detail)
    #     if rejects and verbose:
    #         print("  不满足: " + " / ".join(rejects), flush=True)
    #     if not matched:
    #         continue

    #     notify_count += 1
    #     menpai = detail.menpai if detail else "?"
    #     cond_text = ", ".join(matched)

    #     log(f"★匹配: {menpai} ￥{item.price} → {cond_text}")
    #     if detail:
    #         print(build_detail_text(item.serial_num, detail), flush=True)

    #     if dingtalk_url:
    #         dd_title = f"新账号上架: {menpai} ￥{item.price}"
    #         dd_body = build_dd_message(item, detail, matched)
    #         ok, msg = send_dingtalk(client, dingtalk_url, dd_title, dd_body)
    #         log(f"  → 钉钉{'成功' if ok else '失败: ' + msg}")

    #     notified.add(item.serial_num)
    #     save_notified(notified)

    # log(f"本轮: 检查{len(to_check)} 通知{notify_count} 累计已通知{len(notified)}")


def test_detail(cfg: dict):
    """测试获取详情"""
    sn = cfg.get("test_serial_num", "")
    if not sn:
        log("test_serial_num 未配置")
        return
    detail_url = f"{BASE_URL}/goods/char_detail?serial_num={sn}"
    log(f"测试获取详情: {detail_url}")

    def _run_once(client: httpx.Client, pw_page: Any | None) -> None:
        html = _fetch_html_unified(cfg, client, pw_page, detail_url)
        detail = parse_detail_page(html)
        if not detail:
            log("解析失败: 未找到 charObj")
            return
        print(build_detail_text(sn, detail), flush=True)

    if cfg.get("use_browser"):
        try:
            from playwright.sync_api import sync_playwright  # noqa: PLC0415
        except ImportError:
            log("浏览器模式需要: pip install playwright && playwright install chromium")
            return
        h = _browser_headers()
        with sync_playwright() as p:
            browser = p.chromium.launch(**_chromium_launch_kwargs(cfg))
            try:
                ctx_kw = _playwright_context_options(cfg, h["User-Agent"])
                context = browser.new_context(**ctx_kw)
                page = context.new_page()
                try:
                    with _make_client_from_cfg(cfg) as client:
                        try:
                            _run_once(client, page)
                        except Exception as exc:
                            log(f"获取失败: {exc}")
                finally:
                    page.close()
                    context.close()
            finally:
                browser.close()
    else:
        with _make_client_from_cfg(cfg) as client:
            try:
                _run_once(client, None)
            except Exception as exc:
                log(f"获取失败: {exc}")


def test_dingtalk(cfg: dict):
    """测试钉钉推送 (用详情数据发送)"""
    sn = cfg.get("test_serial_num", "")
    dd_url = cfg.get("dingtalk_url", "")
    if not sn:
        log("test_serial_num 未配置")
        return
    if not dd_url:
        log("dingtalk_url 未配置")
        return

    detail_url = f"{BASE_URL}/goods/char_detail?serial_num={sn}"
    log(f"测试钉钉推送: 获取详情 {sn} ...")

    def _push(client: httpx.Client, pw_page: Any | None) -> None:
        html = _fetch_html_unified(cfg, client, pw_page, detail_url)
        detail = parse_detail_page(html)
        if not detail:
            log("解析失败: 未找到 charObj")
            return

        print(build_detail_text(sn, detail), flush=True)

        item = ListItem()
        item.serial_num = sn
        item.detail_url = detail_url
        item.name = f"{detail.menpai} Lv{detail.level}"
        item.price = detail.price
        item.equip_score = detail.equip_score
        item.list_time = parse_list_time(sn)

        matched, _ = check_conditions(item, detail)
        if not matched:
            matched = ["测试推送"]

        dd_title = f"测试: {detail.menpai} ￥{detail.price}"
        dd_body = build_dd_message(item, detail, matched)
        log("发送钉钉消息...")
        ok, msg = send_dingtalk(client, dd_url, dd_title, dd_body)
        if ok:
            log("钉钉推送成功!")
        else:
            log(f"钉钉推送失败: {msg}")

    if cfg.get("use_browser"):
        try:
            from playwright.sync_api import sync_playwright  # noqa: PLC0415
        except ImportError:
            log("浏览器模式需要: pip install playwright && playwright install chromium")
            return
        h = _browser_headers()
        with sync_playwright() as p:
            browser = p.chromium.launch(**_chromium_launch_kwargs(cfg))
            try:
                ctx_kw = _playwright_context_options(cfg, h["User-Agent"])
                context = browser.new_context(**ctx_kw)
                page = context.new_page()
                try:
                    with _make_client_from_cfg(cfg) as client:
                        try:
                            _push(client, page)
                        except Exception as exc:
                            log(f"失败: {exc}")
                finally:
                    page.close()
                    context.close()
            finally:
                browser.close()
    else:
        with _make_client_from_cfg(cfg) as client:
            try:
                _push(client, None)
            except Exception as exc:
                log(f"失败: {exc}")


def main():

    config_path = DEFAULT_CONFIG_FILE
    command = "monitor"

    args = sys.argv[1:]
    i = 0
    while i < len(args):
        arg = args[i]
        if arg in ("test_detail", "test_dingtalk", "help"):
            command = arg
        elif not arg.startswith("-"):
            config_path = Path(arg)
        i += 1

    if command == "help":
        print(
            "用法:\n"
            "  python cyg_monitor_simple.py                  # 启动监控\n"
            "  python cyg_monitor_simple.py test_detail      # 测试获取详情\n"
            "  python cyg_monitor_simple.py test_dingtalk    # 测试钉钉推送\n"
            "  python cyg_monitor_simple.py help             # 显示帮助\n"
            "\n"
            "配置 cyg_cli_config.json 中 use_browser=true 时用 Playwright 拉取页面\n"
            "（需: pip install playwright && playwright install chromium）\n"
        )
        return

    cfg = load_config(config_path)
    log(f"配置文件: {config_path}")

    if command == "test_detail":
        test_detail(cfg)
    elif command == "test_dingtalk":
        test_dingtalk(cfg)
    else:
        try:
            run(cfg)
        except KeyboardInterrupt:
            log("监控已停止 (Ctrl+C)")


if __name__ == "__main__":
    main()
