"""Windows compositor resources for cached fan artwork, owned by the GUI thread.

Uses only an application's own window. No native imports, windows or devices
are created until the caller has a visible, supported Windows surface.
"""
import ctypes as c
import math
import sys
import time
import uuid
from ctypes import wintypes as w
from functools import lru_cache

from PySide6.QtCore import QObject, Signal, Slot, Qt
from PySide6.QtGui import QColor, QImage, QPainter

P, F, U, D = c.c_void_p, c.c_float, c.c_uint32, c.c_double
PTR = c.POINTER(P)


def _iid(value):
    return (c.c_ubyte * 16).from_buffer_copy(uuid.UUID(value).bytes_le)


_DXGI = _iid("54ec77fa-1377-44e6-8c32-88fd5f44c84c")
_DCOMP = _iid("c37ea93a-e7aa-450d-b16f-9746cb0407f3")
_SURFACE = _iid("cafcb56c-6ac3-4889-bf47-9e23bbd260ec")
_TEXTURE = _iid("6f15aaf2-d208-4e89-9ab4-489535d34f9c")


def _check(code, name):
    if code < 0:
        raise OSError(f"{name}: 0x{code & 0xffffffff:08X}")


@lru_cache(maxsize=36)
def _method(result, types):
    return c.WINFUNCTYPE(result, P, *types)


class _Com:
    """One owned reference, released explicitly on the creating thread."""

    def __init__(self):
        self.ptr = P()

    def call(self, index, name, types=(), *args, result=c.c_long):
        if not self.ptr.value:
            raise RuntimeError("Released graphics resource")
        func = _method(result, types)(c.cast(self.ptr, c.POINTER(PTR))[0][index])
        hr = func(self.ptr, *args)
        if result is c.c_long:
            _check(hr, name)

    def create(self, slot, name, types=(), *args):
        obj = _Com()
        self.call(slot, name, (*types, PTR), *args, c.byref(obj.ptr))
        if not obj.ptr.value:
            raise RuntimeError("Missing " + name)
        return obj

    def close(self):
        if self.ptr.value:
            self.call(2, "Release", result=U)
            self.ptr.value = None


def _release(*objects):
    for obj in objects:
        if obj is not None:
            obj.close()


class Device:
    """Shared hardware-only D3D11 device and DirectComposition command queue."""

    def __init__(self):
        self.d3d, self.context, self.comp = _Com(), _Com(), _Com()
        dxgi = None
        try:
            self._d3dlib, self._dclib = c.WinDLL("d3d11.dll"), c.WinDLL("dcomp.dll")
            create = self._d3dlib.D3D11CreateDevice
            create.argtypes = [P, U, P, U, P, U, U, PTR, P, PTR]
            create.restype = c.c_long
            _check(create(None, 1, None, 0x20, None, 0, 7, c.byref(self.d3d.ptr),
                          None, c.byref(self.context.ptr)), "D3D11CreateDevice")
            dxgi = self.d3d.create(0, "IDXGIDevice", (P,), _DXGI)
            compose = self._dclib.DCompositionCreateDevice
            compose.argtypes, compose.restype = [P, P, PTR], c.c_long
            _check(compose(dxgi.ptr, _DCOMP, c.byref(self.comp.ptr)), "DCompositionCreateDevice")
        except Exception:
            self.close()
            raise
        finally:
            _release(dxgi)

    def close(self):
        _release(self.comp, self.context, self.d3d)

    def commit(self):
        self.comp.call(3, "Commit")

    def surface(self, width, height, bgra):
        """Upload a top-down premultiplied BGRA image only when artwork changes."""
        if not (1 <= width <= 512 and 1 <= height <= 512 and len(bgra) == width*height*4):
            raise ValueError("Invalid artwork extent")
        # DXGI_FORMAT_B8G8R8A8_UNORM, DXGI_ALPHA_MODE_PREMULTIPLIED
        surface = self.comp.create(8, "CreateSurface", (U,U,U,U), width,height,87,1)
        texture, drawing, offset = None, _Com(), w.POINT()
        try:
            surface.call(3, "BeginDraw", (P,P,PTR,P), None,_SURFACE,c.byref(drawing.ptr),c.byref(offset))
            try:
                texture = drawing.create(0, "ID3D11Texture2D", (P,), _TEXTURE)
                # Atlas offsets come from BeginDraw; never write an adjacent page.
                box = (U * 6)(offset.x,offset.y,0,offset.x+width,offset.y+height,1)
                self.context.call(48, "UpdateSubresource", (P,U,P,P,U,U),
                                  texture.ptr,0,box,bgra,width*4,0,result=None)
            finally:
                _release(texture,drawing)
                surface.call(4, "EndDraw")
        except Exception:
            surface.close()
            raise
        return surface


class Target:
    def __init__(self, device, handle, top=True):
        self.device = device
        self.target = self.root = None
        try:
            self.target = device.comp.create(6, "CreateTargetForHwnd", (P,w.BOOL), handle,top)
            self.root = device.comp.create(7, "CreateVisual")
            self.target.call(3, "SetRoot", (P,), self.root.ptr)
        except Exception:
            self.close()
            raise

    def close(self):
        _release(self.root,self.target)


class Sprite:
    """A retained bitmap plus one repeating compositor transform."""
    def __init__(self, owner):
        self.owner = owner
        self.visual = self.rotate = None
        self.placed = False
        self.started = self.speed = self.angle = 0
        self.texture_key = None
        try:
            comp = owner.device.comp
            self.visual = comp.create(7, "CreateVisual")
            self.rotate = comp.create(14, "CreateRotateTransform")
            self.visual.call(7, "SetTransform", (P,), self.rotate.ptr)
            owner.root.call(16, "AddVisual", (P,w.BOOL,P), self.visual.ptr,True,None)
            self.placed = True
        except Exception:
            self.close()
            raise

    def image(self, width, height, bgra):
        surface = self.owner.device.surface(width,height,bgra)
        try:
            self.visual.call(15, "SetContent", (P,), surface.ptr)
            self.rotate.call(6, "CenterX", (F,), width/2)
            self.rotate.call(8, "CenterY", (F,), height/2)
        finally:
            surface.close()

    def position(self, x, y):
        self.visual.call(4, "SetOffsetX", (F,), x)
        self.visual.call(6, "SetOffsetY", (F,), y)

    def animate(self, speed):
        if not math.isfinite(speed) or not .01 <= speed <= 4:
            raise ValueError("Invalid rotor speed")
        now = time.perf_counter()
        angle = (self.angle + (now-self.started)*self.speed*360) % 360
        curve = self.owner.device.comp.create(25, "CreateAnimation")
        try:
            curve.call(5, "AddCubic", (D,F,F,F,F), 0,angle,360*speed,0,0)
            curve.call(7, "AddRepeat", (D,D), 1/speed,1/speed)
            self.rotate.call(3, "SetAngle", (P,), curve.ptr)
            self.angle, self.started, self.speed = angle, now, speed
        finally:
            curve.close()

    def close(self):
        try:
            if self.placed:
                self.placed = False
                self.owner.root.call(17, "RemoveVisual", (P,), self.visual.ptr)
        finally:
            _release(self.rotate,self.visual)



@lru_cache(maxsize=1)
def _blade_path():
    # Reuse the reviewed local Lucide artwork. The center pin stays in QML.
    import re
    from stats_config import ASSETS
    svg = (ASSETS / "assets/lucide/icons/fan.svg").read_text(encoding="utf-8")
    match = re.search(r'<path\s+d="([Mm0-9A-Za-z .,+-]+)"', svg)
    if not match:
        raise ValueError("Missing fan artwork")
    return match[1]


@lru_cache(maxsize=48)
def _bitmap(size, ink, tint, opacity, trail):
    """Rasterize once per size and palette, without baking angular frames."""
    def layer(color):
        data = ('<svg xmlns="http://www.w3.org/2000/svg" width="{0}" height="{0}" '
                'viewBox="0 0 24 24"><path d="{1}" fill="none" stroke="{2}" '
                'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>'
                ).format(size, _blade_path(), QColor.fromRgba(color).name()).encode()
        value = QImage.fromData(data)
        if value.isNull() or value.width() != size or value.height() != size:
            raise ValueError("SVG fan is unavailable")
        return value
    mask, accent = layer(ink), layer(tint)
    image = QImage(size, size, QImage.Format_ARGB32_Premultiplied)
    image.fill(Qt.transparent)
    painter = QPainter(image)
    try:
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        painter.save()
        painter.translate(size/2, size/2)
        painter.rotate(-16)
        painter.translate(-size/2, -size/2)
        painter.setOpacity(.18 * opacity * trail)
        painter.drawImage(0, 0, mask)
        painter.restore()
        painter.setOpacity(1 - (1-opacity)**6)
        painter.drawImage(0, 0, mask)
        painter.setOpacity(opacity)
        painter.drawImage(0, 0, accent)
    finally:
        painter.end()
    return bytes(image.constBits())


class GraphicsPool:
    """One device across monitors. No device is allocated for a static bar."""
    def __init__(self):
        self.device = None
        self.owners = 0

    def bind(self, handle):
        if self.device is None:
            self.device = Device()
        try:
            target = Target(self.device, handle)
        except Exception:
            if not self.owners:
                self.device.close()
                self.device = None
            raise
        self.owners += 1
        return target

    def unbind(self, target):
        target.close()
        self.owners -= 1
        if not self.owners:
            self.device.close()
            self.device = None


class FanPresenter(QObject):
    """One compositor target per top bar. Fallback is the existing QML icon."""
    invalidated = Signal()

    def __init__(self, window, pool, binding, validate):
        super().__init__(window)
        self.pool = pool
        self.window, self.binding, self.validate = window, binding, validate
        self.target = None
        self.sprites = {}
        self.closed = False
        self.failure = ""
        self.uploads = self.updates = 0

    @Slot(int, "QVariantMap", result=bool)
    def present(self, token, spec):
        if self.closed or self.failure or not self.window.isVisible():
            return False
        try:
            scale = self.window.devicePixelRatio()
            size = round(float(spec["size"])*scale)
            x, y = round(float(spec["x"])*scale), round(float(spec["y"])*scale)
            if (not 4 <= size <= 256 or x < -1 or y < -1
                    or x+size > round(self.window.width()*scale)+1
                    or y+size > round(self.window.height()*scale)+1):
                self.remove(token)
                return False
            ink, tone = QColor(spec["ink"]), QColor(spec["tone"])
            strength, trail = round(spec["opacity"], 2), round(spec["trail"], 2)
            texture = size, ink.rgba(), tone.rgba(), strength, trail
            speed = round(float(spec["speed"]), 3)
            if not (ink.isValid() and tone.isValid() and 0 <= strength <= 1 and 0 <= trail <= 1):
                raise ValueError("Invalid fan palette")
            if self.target is None:
                self.validate(self.binding.token)
                if int(self.window.winId()) != self.binding.hwnd:
                    raise RuntimeError("Replaced fan surface")
                self.target = self.pool.bind(self.binding.hwnd)
            sprite = self.sprites.get(token)
            if sprite is None:
                sprite = Sprite(self.target)
                sprite.location = None
                self.sprites[token] = sprite
            changed = False
            if sprite.texture_key != texture:
                sprite.image(size, size, _bitmap(*texture))
                sprite.texture_key = texture
                self.uploads += 1
                changed = True
            if sprite.location != (x, y):
                sprite.position(x, y)
                sprite.location = (x, y)
                changed = True
            if abs(sprite.speed - speed) >= .003:
                sprite.animate(speed)
                changed = True
            if changed:
                self.target.device.commit()
                self.updates += 1
            return True
        except Exception as error:
            self._fallback(error)
            return False

    @Slot(int)
    def remove(self, token):
        sprite = self.sprites.pop(token, None)
        if sprite is None:
            return
        try:
            sprite.close()
            self.target.device.commit()
            if not self.sprites:
                self._release()
        except Exception as error:
            self._fallback(error)

    def _release(self):
        import contextlib
        target, self.target = self.target, None
        for sprite in self.sprites.values():
            with contextlib.suppress(OSError, RuntimeError):
                sprite.close()
        self.sprites.clear()
        if target is not None:
            with contextlib.suppress(OSError, RuntimeError):
                target.target.call(3, "SetRoot", (P,), None)
                target.device.commit()
            self.pool.unbind(target)

    def _fallback(self, error):
        self.failure = type(error).__name__
        self._release()
        self.invalidated.emit()

    def check(self):
        if self.closed or self.target is None:
            return
        try:
            valid = w.BOOL()
            self.target.device.comp.call(26, "CheckDeviceState", (P,), c.byref(valid))
            if not valid.value:
                raise RuntimeError("Graphics device no longer valid")
        except Exception as error:
            self._fallback(error)

    def reset(self):
        if not self.closed:
            self._release()
            self.failure = ""
            self.invalidated.emit()

    def status(self):
        return dict(active=len(self.sprites), updates=self.updates, uploads=self.uploads,
                    fallback=self.failure)

    def close(self):
        if self.closed:
            return
        self.closed = True
        self._release()
        self.window = self.binding = self.validate = None
