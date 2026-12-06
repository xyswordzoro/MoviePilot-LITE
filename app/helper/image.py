import io
from pathlib import Path
from typing import Optional, List, Tuple

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

from app.chain.mediaserver import MediaServerChain
from app.chain.tmdb import TmdbChain
from app.core.cache import cached, FileCache, AsyncFileCache
from app.core.config import settings
from app.log import logger
from app.utils.http import RequestUtils, AsyncRequestUtils
from app.utils.ip import IpUtils
from app.utils.security import SecurityUtils
from app.utils.singleton import Singleton


class WallpaperHelper(metaclass=Singleton):
    """
    壁纸帮助类
    """

    def get_wallpaper(self) -> Optional[str]:
        """
        获取登录页面壁纸
        """
        if settings.WALLPAPER == "bing":
            return self.get_bing_wallpaper()
        elif settings.WALLPAPER == "mediaserver":
            return self.get_mediaserver_wallpaper()
        elif settings.WALLPAPER == "customize":
            return self.get_customize_wallpaper()
        elif settings.WALLPAPER == "tmdb":
            return self.get_tmdb_wallpaper()
        elif settings.WALLPAPER == "pure":
            return "/wallpaper-pure.jpg"
        return ''

    def get_wallpapers(self, num: int = 10) -> List[str]:
        """
        获取登录页面壁纸列表
        """
        if settings.WALLPAPER == "bing":
            return self.get_bing_wallpapers(num)
        elif settings.WALLPAPER == "mediaserver":
            return self.get_mediaserver_wallpapers(num)
        elif settings.WALLPAPER == "customize":
            return self.get_customize_wallpapers()
        elif settings.WALLPAPER == "tmdb":
            return self.get_tmdb_wallpapers(num)
        elif settings.WALLPAPER == "pure":
            return ["/wallpaper-pure.jpg"]
        return []

    @cached(maxsize=1, ttl=3600)
    def get_tmdb_wallpaper(self) -> Optional[str]:
        """
        获取TMDB每日壁纸
        """
        return TmdbChain().get_random_wallpager()

    @cached(maxsize=1, ttl=3600, skip_empty=True)
    def get_tmdb_wallpapers(self, num: int = 10) -> List[str]:
        """
        获取7天的TMDB每日壁纸
        """
        return TmdbChain().get_trending_wallpapers(num)

    @cached(maxsize=1, ttl=3600)
    def get_bing_wallpaper(self) -> Optional[str]:
        """
        获取Bing每日壁纸
        """
        url = "https://cn.bing.com/HPImageArchive.aspx?format=js&idx=0&n=1"
        resp = RequestUtils(timeout=5).get_res(url)
        if resp and resp.status_code == 200:
            try:
                result = resp.json()
                if isinstance(result, dict):
                    for image in result.get('images') or []:
                        return f"https://cn.bing.com{image.get('url')}" if 'url' in image else ''
            except Exception as err:
                print(str(err))
        return None

    @cached(maxsize=1, ttl=3600, skip_empty=True)
    def get_bing_wallpapers(self, num: int = 7) -> List[str]:
        """
        获取7天的Bing每日壁纸
        """
        url = f"https://cn.bing.com/HPImageArchive.aspx?format=js&idx=0&n={num}"
        resp = RequestUtils(timeout=5).get_res(url)
        if resp and resp.status_code == 200:
            try:
                result = resp.json()
                if isinstance(result, dict):
                    return [f"https://cn.bing.com{image.get('url')}" for image in result.get('images') or []]
            except Exception as err:
                print(str(err))
        return []

    @cached(maxsize=1, ttl=3600)
    def get_mediaserver_wallpaper(self) -> Optional[str]:
        """
        获取媒体服务器壁纸
        """
        return MediaServerChain().get_latest_wallpaper()

    @cached(maxsize=1, ttl=3600, skip_empty=True)
    def get_mediaserver_wallpapers(self, num: int = 10) -> List[str]:
        """
        获取媒体服务器壁纸列表
        """
        return MediaServerChain().get_latest_wallpapers(count=num)

    @cached(maxsize=1, ttl=3600)
    def get_customize_wallpaper(self) -> Optional[str]:
        """
        获取自定义壁纸api壁纸
        """
        wallpaper_list = self.get_customize_wallpapers()
        if wallpaper_list:
            return wallpaper_list[0]
        return None

    @cached(maxsize=1, ttl=3600, skip_empty=True)
    def get_customize_wallpapers(self) -> List[str]:
        """
        获取自定义壁纸api壁纸
        """

        def find_files_with_suffixes(obj, suffixes: List[str]) -> List[str]:
            """
            递归查找对象中所有包含特定后缀的文件，返回匹配的字符串列表
            支持输入：字典、列表、字符串
            """
            _result = []

            # 处理字符串
            if isinstance(obj, str):
                if obj.endswith(tuple(suffixes)):
                    _result.append(obj)

            # 处理字典
            elif isinstance(obj, dict):
                for value in obj.values():
                    _result.extend(find_files_with_suffixes(value, suffixes))

            # 处理列表
            elif isinstance(obj, list):
                for item in obj:
                    _result.extend(find_files_with_suffixes(item, suffixes))

            return _result

        # 判断是否存在自定义壁纸api
        if settings.CUSTOMIZE_WALLPAPER_API_URL:
            wallpaper_list = []
            resp = RequestUtils(timeout=15).get_res(settings.CUSTOMIZE_WALLPAPER_API_URL)
            if resp and resp.status_code == 200:
                # 如果返回的是图片格式
                content_type = resp.headers.get('Content-Type')
                if content_type and content_type.lower().startswith('image/'):
                    wallpaper_list.append(settings.CUSTOMIZE_WALLPAPER_API_URL)
                else:
                    try:
                        result = resp.json()
                        if isinstance(result, list) or isinstance(result, dict) or isinstance(result, str):
                            wallpaper_list = find_files_with_suffixes(result, settings.SECURITY_IMAGE_SUFFIXES)
                    except Exception as err:
                        print(str(err))
            return wallpaper_list
        else:
            return []


class ImageHelper(metaclass=Singleton):

    def __init__(self):
        _base_path = settings.CACHE_PATH
        _ttl = settings.GLOBAL_IMAGE_CACHE_DAYS * 24 * 3600
        self.file_cache = FileCache(base=_base_path, ttl=_ttl)
        self.async_file_cache = AsyncFileCache(base=_base_path, ttl=_ttl)

    @staticmethod
    def _prepare_cache_path(url: str) -> str:
        """缓存路径"""
        sanitized_path = SecurityUtils.sanitize_url_path(url)
        cache_path = Path(sanitized_path)
        if not cache_path.suffix:
            cache_path = cache_path.with_suffix(".jpg")
        return cache_path.as_posix()

    @staticmethod
    def get_image_mime_type(content: bytes, verify: bool = True) -> Optional[str]:
        """
        根据图片内容返回 Pillow 识别的图片 MIME 类型。

        外部响应在写入缓存前需要完整校验；已校验的缓存只需读取格式头。
        非图片或可脚本化的 MIME 类型不作为图片代理响应。
        """
        if not content:
            return None
        # SVG 不是 Pillow 能识别的位图，且图片代理明确不返回 SVG（存在 XSS 风险）。
        # 提前静默跳过，避免每次加载 SVG 图标都刷一条 WARNING。
        head = content[:2048].lstrip().lower()
        if head.startswith(b"<svg") or (
                (head.startswith(b"<?xml") or head.startswith(b"<!--"))
                and b"<svg" in head
        ):
            return None
        try:
            with Image.open(io.BytesIO(content)) as image:
                image_format = (image.format or "").upper()
                if verify:
                    image.verify()
            mime_type = Image.MIME.get(image_format)
            if (
                not mime_type
                or not mime_type.startswith("image/")
                or mime_type == "image/svg+xml"
            ):
                return None
            return mime_type
        except Exception as err:
            logger.warning(f"Invalid image format: {err}")
            return None

    @staticmethod
    def _get_request_params(url: str, proxy: Optional[bool], cookies: Optional[str | dict]) -> dict:
        """获取参数"""
        referer = "https://movie.douban.com/" if "doubanio.com" in url else None
        if proxy is None:
            proxies = settings.PROXY if not (referer or IpUtils.is_internal(url)) else None
        else:
            proxies = settings.PROXY if proxy else None
        return {
            "ua": settings.NORMAL_USER_AGENT,
            "proxies": proxies,
            "referer": referer,
            "cookies": cookies,
            "accept_type": "image/avif,image/webp,image/apng,*/*",
        }

    def fetch_image(
        self,
        url: str,
        proxy: Optional[bool] = None,
        use_cache: bool = True,
        cookies: Optional[str | dict] = None) -> Optional[bytes]:
        """
        获取图片（同步版本）
        """
        result = self.fetch_image_with_mime_type(
            url=url,
            proxy=proxy,
            use_cache=use_cache,
            cookies=cookies,
        )
        return result[0] if result else None

    def fetch_image_with_mime_type(
        self,
        url: str,
        proxy: Optional[bool] = None,
        use_cache: bool = True,
        cookies: Optional[str | dict] = None,
    ) -> Optional[tuple[bytes, str]]:
        """
        同步获取图片及其内容识别 MIME 类型。

        网络响应在写入缓存前完整验证一次；缓存命中仅重新识别格式头。
        """
        if not url:
            return None

        cache_path = self._prepare_cache_path(url)

        # 检查缓存
        if use_cache:
            content = self.file_cache.get(cache_path, region="images")
            if content:
                mime_type = self.get_image_mime_type(content, verify=False)
                if mime_type:
                    return content, mime_type

        # 请求远程图片
        params = self._get_request_params(url, proxy, cookies)
        response = RequestUtils(**params).get_res(url=url)
        if response is None or response.status_code != 200:
            logger.warn(f"Failed to fetch image from URL: {url}")
            return None

        content = response.content
        mime_type = self.get_image_mime_type(content)
        if not mime_type:
            return None

        # 保存缓存
        self.file_cache.set(cache_path, content, region="images")
        return content, mime_type

    async def async_fetch_image(
        self,
        url: str,
        proxy: Optional[bool] = None,
        use_cache: bool = True,
        cookies: Optional[str | dict] = None) -> Optional[bytes]:
        """
        获取图片（异步版本）
        """
        result = await self.async_fetch_image_with_mime_type(
            url=url,
            proxy=proxy,
            use_cache=use_cache,
            cookies=cookies,
        )
        return result[0] if result else None

    async def async_fetch_image_with_mime_type(
        self,
        url: str,
        proxy: Optional[bool] = None,
        use_cache: bool = True,
        cookies: Optional[str | dict] = None,
    ) -> Optional[tuple[bytes, str]]:
        """
        异步获取图片及其内容识别 MIME 类型。

        网络响应在写入缓存前完整验证一次；缓存命中仅重新识别格式头。
        """
        if not url:
            return None

        cache_path = self._prepare_cache_path(url)

        # 检查缓存
        if use_cache:
            content = await self.async_file_cache.get(cache_path, region="images")
            if content:
                mime_type = self.get_image_mime_type(content, verify=False)
                if mime_type:
                    return content, mime_type

        # 请求远程图片
        params = self._get_request_params(url, proxy, cookies)
        response = await AsyncRequestUtils(**params).get_res(url=url)
        if response is None or response.status_code != 200:
            logger.warn(f"Failed to fetch image from URL: {url}")
            return None

        content = response.content
        mime_type = self.get_image_mime_type(content)
        if not mime_type:
            return None

        # 保存缓存
        await self.async_file_cache.set(cache_path, content, region="images")
        return content, mime_type

    @staticmethod
    def _load_card_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
        """
        加载支持中文的通知卡片字体，优先匹配系统无衬线字体，缺失时回退默认字体。
        """
        candidates = (
            [
                "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
                "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
                "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
                "C:/Windows/Fonts/msyhbd.ttc",
                "C:/Windows/Fonts/msyh.ttc",
                "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
            ]
            if bold
            else [
                "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
                "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
                "C:/Windows/Fonts/msyh.ttc",
                "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
            ]
        )
        for font_path in candidates:
            if Path(font_path).is_file():
                try:
                    return ImageFont.truetype(font_path, size=size)
                except Exception:
                    continue
        return ImageFont.load_default()

    @staticmethod
    def _round_card_corners(image: Image.Image, radius: int) -> Image.Image:
        """
        为图片裁剪圆角透明通道。
        """
        mask = Image.new("L", image.size, 0)
        draw = ImageDraw.Draw(mask)
        draw.rounded_rectangle([(0, 0), image.size], radius=radius, fill=255)
        rounded = image.copy().convert("RGBA")
        rounded.putalpha(mask)
        return rounded

    @staticmethod
    def _truncate_text_to_width(
        draw: ImageDraw.ImageDraw,
        text: str,
        font: ImageFont.FreeTypeFont,
        max_width: int,
    ) -> str:
        """
        按最大像素宽度截断文本并追加省略号。
        """
        if not text:
            return ""
        bbox = draw.textbbox((0, 0), text, font=font)
        if bbox[2] - bbox[0] <= max_width:
            return text
        ellipsis = "…"
        trimmed = text
        while trimmed:
            candidate = trimmed + ellipsis
            cbox = draw.textbbox((0, 0), candidate, font=font)
            if cbox[2] - cbox[0] <= max_width:
                return candidate
            trimmed = trimmed[:-1]
        return ellipsis

    def render_notification_card(
        self,
        status_text: str,
        title: str,
        year: Optional[str] = None,
        episode_tag: Optional[str] = None,
        category: Optional[str] = None,
        specs: Optional[List[Tuple[str, str]]] = None,
        timestamp: Optional[str] = None,
        accent_color: Tuple[int, int, int] = (56, 189, 248),
        backdrop_bytes: Optional[bytes] = None,
        poster_bytes: Optional[bytes] = None,
    ) -> Optional[bytes]:
        """
        渲染流媒体海报融合通知卡片图片，返回 PNG 字节流。

        :param status_text: 顶部状态胶囊文案（如“开始下载”、“已入库”）
        :param title: 媒体主标题
        :param year: 年份文本
        :param episode_tag: 季集标签（如 S01E170）
        :param category: 媒体类别标签（如 动漫、电影）
        :param specs: 底部玻璃态规格卡列表，最多展示 3 项，格式为 [(标签, 值)]
        :param timestamp: 底部时间戳文本
        :param accent_color: 状态主题色 RGB 元组
        :param backdrop_bytes: 背景横图字节流
        :param poster_bytes: 竖版海报字节流
        :return: PNG 图片字节流，渲染失败时返回 None
        """
        try:
            width, height = 1200, 675
            bg_source = backdrop_bytes or poster_bytes
            if bg_source:
                with Image.open(io.BytesIO(bg_source)) as src_im:
                    art = src_im.convert("RGBA")
                bg = ImageOps.fit(
                    art, (width, height), method=Image.Resampling.LANCZOS
                ).convert("RGBA")
                blurred_bg = bg.filter(ImageFilter.GaussianBlur(radius=10))
                blend_mask = Image.new("L", (width, height), 0)
                bdraw = ImageDraw.Draw(blend_mask)
                for x in range(width):
                    if x < 480:
                        alpha = 210
                    elif x < 950:
                        alpha = int(210 * (1 - (x - 480) / (950 - 480)))
                    else:
                        alpha = 0
                    bdraw.line([(x, 0), (x, height)], fill=alpha)
                bg = Image.composite(blurred_bg, bg, blend_mask)
            else:
                art = None
                bg = Image.new("RGBA", (width, height), (12, 19, 38, 255))

            # 方向性深海蓝渐变遮罩，保证左侧文字与规格卡在亮色背景下依然高对比度
            scrim = Image.new("RGBA", (width, height), (0, 0, 0, 0))
            sdraw = ImageDraw.Draw(scrim)
            for x in range(width):
                alpha = int(232 - 142 * ((x / width) ** 0.9))
                sdraw.line([(x, 0), (x, height)], fill=(8, 13, 28, alpha))
            v_scrim = Image.new("RGBA", (width, height), (0, 0, 0, 0))
            vdraw = ImageDraw.Draw(v_scrim)
            start_y = int(height * 0.45)
            for y in range(start_y, height):
                alpha = int(135 * (((y - start_y) / (height - start_y)) ** 1.3))
                vdraw.line([(0, y), (width, y)], fill=(5, 9, 20, alpha))

            canvas = Image.alpha_composite(bg, scrim)
            canvas = Image.alpha_composite(canvas, v_scrim)

            # 左侧 2:3 圆角海报图（居中适中比例，兼顾小屏清晰度与留白）
            poster_src = poster_bytes or backdrop_bytes
            poster_w, poster_h = 316, 474
            poster_x, poster_y = 56, (height - poster_h) // 2
            has_poster = False
            if poster_src:
                with Image.open(io.BytesIO(poster_src)) as p_im:
                    poster_raw = p_im.convert("RGBA")
                poster_fit = ImageOps.fit(
                    poster_raw,
                    (poster_w, poster_h),
                    method=Image.Resampling.LANCZOS,
                    centering=(0.5, 0.45),
                )
                poster_rounded = self._round_card_corners(poster_fit, radius=20)
                shadow = Image.new("RGBA", (poster_w + 48, poster_h + 48), (0, 0, 0, 0))
                sh_draw = ImageDraw.Draw(shadow)
                sh_draw.rounded_rectangle(
                    [(24, 24), (poster_w + 24, poster_h + 24)],
                    radius=22,
                    fill=(0, 0, 0, 185),
                )
                shadow = shadow.filter(ImageFilter.GaussianBlur(radius=18))
                canvas.alpha_composite(shadow, (poster_x - 24, poster_y - 16))
                canvas.alpha_composite(poster_rounded, (poster_x, poster_y))
                has_poster = True

            glass = Image.new("RGBA", (width, height), (0, 0, 0, 0))
            gdraw = ImageDraw.Draw(glass)
            if has_poster:
                gdraw.rounded_rectangle(
                    [(poster_x, poster_y), (poster_x + poster_w, poster_y + poster_h)],
                    radius=20,
                    outline=(255, 255, 255, 80),
                    width=2,
                )

            right_x = (poster_x + poster_w + 48) if has_poster else 64
            right_max_w = width - right_x - 48

            f_pill = self._load_card_font(26, bold=True)
            f_title = self._load_card_font(72, bold=True)
            f_year = self._load_card_font(38, bold=False)
            f_badge = self._load_card_font(27, bold=True)
            f_label = self._load_card_font(22, bold=False)
            f_val = self._load_card_font(28, bold=True)
            f_time = self._load_card_font(24, bold=False)

            ar, ag, ab = accent_color

            # 1. 状态胶囊
            pill_y = poster_y + 4
            st_bbox = gdraw.textbbox((0, 0), status_text, font=f_pill)
            pill_w = (st_bbox[2] - st_bbox[0]) + 64
            pill_h = 48
            gdraw.rounded_rectangle(
                [(right_x, pill_y), (right_x + pill_w, pill_y + pill_h)],
                radius=24,
                fill=(ar, ag, ab, 52),
                outline=(ar, ag, ab, 175),
                width=2,
            )
            gdraw.ellipse(
                [(right_x + 18, pill_y + 16), (right_x + 34, pill_y + 32)],
                fill=(ar, ag, ab, 255),
            )

            # 2. 主标题与年份
            title_y = pill_y + 66
            year_text = f"({year})" if year else ""
            year_w = 0
            if year_text:
                yb = gdraw.textbbox((0, 0), year_text, font=f_year)
                year_w = (yb[2] - yb[0]) + 18
            display_title = self._truncate_text_to_width(
                gdraw, title, f_title, max_width=max(220, right_max_w - year_w)
            )

            # 3. 季集与类别标签行
            row_y = title_y + 100
            tag_x = right_x
            ep_w = 0
            if episode_tag:
                ep_b = gdraw.textbbox((0, 0), episode_tag, font=f_badge)
                ep_w = (ep_b[2] - ep_b[0]) + 38
                gdraw.rounded_rectangle(
                    [(tag_x, row_y), (tag_x + ep_w, row_y + 46)],
                    radius=12,
                    fill=(ar, ag, ab, 48),
                    outline=(ar, ag, ab, 155),
                    width=2,
                )
                tag_x += ep_w + 14

            if category:
                cat_b = gdraw.textbbox((0, 0), category, font=f_badge)
                cat_w = (cat_b[2] - cat_b[0]) + 36
                gdraw.rounded_rectangle(
                    [(tag_x, row_y), (tag_x + cat_w, row_y + 46)],
                    radius=12,
                    fill=(255, 255, 255, 30),
                    outline=(255, 255, 255, 76),
                    width=2,
                )

            # 4. 玻璃态规格卡（最多 3 项，按文本宽度自适应）
            spec_items = [item for item in (specs or []) if item[0] and item[1]][:3]
            spec_y = row_y + (70 if (episode_tag or category) else 16)
            spec_cards = []
            if spec_items:
                cur_x = right_x
                for s_label, s_val in spec_items:
                    lb = gdraw.textbbox((0, 0), s_label, font=f_label)
                    vb = gdraw.textbbox((0, 0), s_val, font=f_val)
                    needed_w = max(lb[2] - lb[0], vb[2] - vb[0]) + 40
                    card_w = max(140, min(needed_w, 320))
                    if cur_x + card_w > width - 48:
                        break
                    gdraw.rounded_rectangle(
                        [(cur_x, spec_y), (cur_x + card_w, spec_y + 98)],
                        radius=16,
                        fill=(8, 13, 28, 185),
                        outline=(255, 255, 255, 65),
                        width=2,
                    )
                    spec_cards.append((cur_x, card_w, s_label, s_val))
                    cur_x += card_w + 16

            canvas = Image.alpha_composite(canvas, glass)
            draw = ImageDraw.Draw(canvas)

            draw.text(
                (right_x + 44, pill_y + 8),
                status_text,
                font=f_pill,
                fill=(224, 242, 254, 255),
            )
            draw.text(
                (right_x, title_y),
                display_title,
                font=f_title,
                fill=(255, 255, 255, 255),
            )
            if year_text:
                tb = draw.textbbox((right_x, title_y), display_title, font=f_title)
                draw.text(
                    (tb[2] + 18, title_y + 28),
                    year_text,
                    font=f_year,
                    fill=(226, 232, 240, 210),
                )

            cur_tag_x = right_x
            if episode_tag:
                draw.text(
                    (cur_tag_x + 19, row_y + 7),
                    episode_tag,
                    font=f_badge,
                    fill=(224, 242, 254, 255),
                )
                cur_tag_x += ep_w + 14
            if category:
                draw.text(
                    (cur_tag_x + 18, row_y + 7),
                    category,
                    font=f_badge,
                    fill=(248, 250, 252, 245),
                )

            for cx, cw, s_label, s_val in spec_cards:
                draw.text(
                    (cx + 18, spec_y + 14),
                    s_label,
                    font=f_label,
                    fill=(203, 213, 225, 240),
                )
                val_text = self._truncate_text_to_width(
                    draw, s_val, f_val, max_width=cw - 32
                )
                draw.text(
                    (cx + 18, spec_y + 45),
                    val_text,
                    font=f_val,
                    fill=(255, 255, 255, 255),
                )

            # 5. 底部时间戳与标识
            foot_y = (spec_y + 122) if spec_cards else (row_y + 84)
            if timestamp:
                draw.text(
                    (right_x, foot_y),
                    timestamp,
                    font=f_time,
                    fill=(226, 232, 240, 205),
                )
            mp_text = "MoviePilot"
            mp_b = draw.textbbox((0, 0), mp_text, font=f_time)
            draw.text(
                (width - 48 - (mp_b[2] - mp_b[0]), foot_y),
                mp_text,
                font=f_time,
                fill=(255, 255, 255, 130),
            )

            buf = io.BytesIO()
            canvas.convert("RGB").save(buf, format="PNG", optimize=True)
            return buf.getvalue()
        except Exception as err:
            logger.warning(f"渲染通知卡片失败: {err}")
            return None
