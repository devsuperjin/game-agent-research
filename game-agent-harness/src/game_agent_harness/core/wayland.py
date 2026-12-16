"""GNOME Wayland capture and input through Mutter's session D-Bus APIs."""

import asyncio
import contextlib
import shutil
import time

from dbus_next import DBusError, Variant
from dbus_next.aio import MessageBus

REMOTE_DESKTOP = "org.gnome.Mutter.RemoteDesktop"
SCREEN_CAST = "org.gnome.Mutter.ScreenCast"
REMOTE_PATH = "/org/gnome/Mutter/RemoteDesktop"
SCREEN_PATH = "/org/gnome/Mutter/ScreenCast"
BTN_LEFT = 272


def capture_size(width, height, limit=1024):
    scale = min(1.0, limit / max(width, height))
    return max(2, int(width * scale) // 2 * 2), max(2, int(height * scale) // 2 * 2)


def take_jpegs(buffer: bytearray):
    """Remove complete JPEG frames from a byte buffer."""
    frames = []
    while True:
        start = buffer.find(b"\xff\xd8")
        if start < 0:
            if buffer.endswith(b"\xff"):
                del buffer[:-1]
            else:
                buffer.clear()
            break
        if start:
            del buffer[:start]
        end = _jpeg_end(buffer)
        if end is None:
            break
        frames.append(bytes(buffer[:end]))
        del buffer[:end]
    return frames


def _jpeg_end(data: bytearray):
    i, n = 2, len(data)
    while i < n:
        if data[i] != 0xFF:
            return None
        while i < n and data[i] == 0xFF:
            i += 1
        if i >= n:
            return None
        marker = data[i]
        i += 1
        if marker == 0xD9:
            return i
        if marker == 0x00 or marker == 0x01 or 0xD0 <= marker <= 0xD7:
            continue
        if i + 2 > n:
            return None
        length = int.from_bytes(data[i : i + 2], "big")
        if length < 2:
            return None
        if marker == 0xDA:
            i += length
            while True:
                j = data.find(b"\xff", i)
                if j < 0 or j + 1 >= n:
                    return None
                nxt = data[j + 1]
                if nxt == 0x00 or 0xD0 <= nxt <= 0xD7:
                    i = j + 2
                    continue
                if nxt == 0xFF:
                    i = j + 1
                    continue
                i = j
                break
            continue
        if i + length > n:
            return None
        i += length
    return None


class Wayland:
    def __init__(self, bus):
        self._bus = bus
        self._rd_session = None
        self._stream_path = None
        self._proc = None
        self._reader = None
        self._stderr = None
        self._latest = None
        self._seq = 0
        self._ended = False
        self._error = None
        self._stderr_text = ""
        self._returncode = None
        self._closed = False

    @classmethod
    async def open(cls, region):
        left, top, width, height = region
        bus = await MessageBus().connect()
        session = cls(bus)
        try:
            rd_intro = await bus.introspect(REMOTE_DESKTOP, REMOTE_PATH)
            rd_obj = bus.get_proxy_object(REMOTE_DESKTOP, REMOTE_PATH, rd_intro)
            rd_iface = rd_obj.get_interface(REMOTE_DESKTOP)
            rd_path = await rd_iface.call_create_session()
            rd_intro = await bus.introspect(REMOTE_DESKTOP, rd_path)
            rd_obj = bus.get_proxy_object(REMOTE_DESKTOP, rd_path, rd_intro)
            rd_session = rd_obj.get_interface(f"{REMOTE_DESKTOP}.Session")
            session._rd_session = rd_session
            session_id = await rd_session.get_session_id()

            sc_intro = await bus.introspect(SCREEN_CAST, SCREEN_PATH)
            sc_obj = bus.get_proxy_object(SCREEN_CAST, SCREEN_PATH, sc_intro)
            sc_iface = sc_obj.get_interface(SCREEN_CAST)
            sc_path = await sc_iface.call_create_session(
                {"remote-desktop-session-id": Variant("s", session_id)}
            )
            sc_intro = await bus.introspect(SCREEN_CAST, sc_path)
            sc_obj = bus.get_proxy_object(SCREEN_CAST, sc_path, sc_intro)
            sc_session = sc_obj.get_interface(f"{SCREEN_CAST}.Session")

            await rd_session.call_start()
            stream_path = await sc_session.call_record_area(
                left,
                top,
                width,
                height,
                {"cursor-mode": Variant("u", 1)},
            )
            session._stream_path = stream_path

            stream_intro = await bus.introspect(SCREEN_CAST, stream_path)
            stream_obj = bus.get_proxy_object(SCREEN_CAST, stream_path, stream_intro)
            stream_iface = stream_obj.get_interface(f"{SCREEN_CAST}.Stream")
            loop = asyncio.get_running_loop()
            node = loop.create_future()

            def added(node_id):
                if not node.done():
                    node.set_result(node_id)

            stream_iface.on_pipe_wire_stream_added(added)
            await stream_iface.call_start()
            node_id = await asyncio.wait_for(node, 5)
            await session._start_capture(node_id, width, height)
            return session
        except Exception as exc:
            await session.close()
            raise RuntimeError(f"Wayland session failed: {exc}") from exc
        except BaseException:
            await session.close()
            raise

    async def _start_capture(self, node_id, width, height):
        gst = shutil.which("gst-launch-1.0")
        if not gst:
            raise RuntimeError("gst-launch-1.0 is required for Wayland capture")
        out_w, out_h = capture_size(width, height)
        cmd = [
            gst,
            "-q",
            "pipewiresrc",
            f"path={node_id}",
            "!",
            "videoconvert",
        ]
        if (out_w, out_h) != (width, height):
            cmd += [
                "!",
                "videoscale",
                "!",
                f"video/x-raw,width={out_w},height={out_h}",
            ]
        cmd += ["!", "jpegenc", "quality=80", "!", "fdsink", "fd=1"]
        self._proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        self._stderr = asyncio.create_task(self._drain_stderr())
        self._reader = asyncio.create_task(self._read_frames())

    async def _drain_stderr(self):
        data = bytearray()
        try:
            while chunk := await self._proc.stderr.read(4096):
                data.extend(chunk)
                if len(data) > 4096:
                    del data[:-4096]
        finally:
            self._stderr_text = data.decode(errors="replace")

    async def _read_frames(self):
        buffer = bytearray()
        try:
            while chunk := await self._proc.stdout.read(1 << 16):
                buffer.extend(chunk)
                for jpeg in take_jpegs(buffer):
                    self._latest = (time.monotonic(), jpeg)
                    self._seq += 1
        except asyncio.CancelledError:
            raise
        except (OSError, ValueError) as exc:
            self._error = f"{type(exc).__name__}: {exc}"
        finally:
            with contextlib.suppress(TimeoutError, OSError, ValueError):
                self._returncode = await asyncio.wait_for(self._proc.wait(), 1)
            if self._stderr:
                with contextlib.suppress(TimeoutError, OSError, ValueError):
                    await asyncio.wait_for(self._stderr, 1)
            self._ended = True

    def _failure(self):
        detail = (
            self._error
            or self._stderr_text.strip()
            or f"gst-launch-1.0 exited with code {self._returncode}"
        )
        return f"Wayland capture ended: {detail}"

    async def frames(self, fps):
        while self._seq == 0:
            if self._ended:
                if self._closed:
                    return
                raise RuntimeError(self._failure())
            await asyncio.sleep(0.002)
        interval = 1 / fps
        next_time = time.monotonic()
        while True:
            _, jpeg = self._latest
            yield time.monotonic(), jpeg
            if self._ended:
                if self._closed:
                    return
                raise RuntimeError(self._failure())
            next_time += interval
            delay = next_time - time.monotonic()
            if delay > 0:
                await asyncio.sleep(delay)
            else:
                next_time = time.monotonic()

    async def pointer(self, x, y):
        await self._rd_session.call_notify_pointer_motion_absolute(
            self._stream_path, float(x), float(y)
        )
        await asyncio.sleep(0.02)

    async def click(self):
        await self._rd_session.call_notify_pointer_button(BTN_LEFT, True)
        await asyncio.sleep(0.03)
        await self._rd_session.call_notify_pointer_button(BTN_LEFT, False)

    async def tap(self, keysym):
        await self._rd_session.call_notify_keyboard_keysym(keysym, True)
        await asyncio.sleep(0.03)
        await self._rd_session.call_notify_keyboard_keysym(keysym, False)

    async def close(self):
        if self._closed:
            return
        self._closed = True
        if self._rd_session:
            with contextlib.suppress(TimeoutError, OSError, EOFError, DBusError):
                await asyncio.wait_for(self._rd_session.call_stop(), 1)
        if self._proc and self._proc.returncode is None:
            self._proc.terminate()
            try:
                await asyncio.wait_for(self._proc.wait(), 2)
            except TimeoutError:
                self._proc.kill()
                await self._proc.wait()
        tasks = [task for task in (self._reader, self._stderr) if task]
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        self._bus.disconnect()
