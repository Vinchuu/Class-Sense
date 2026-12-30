"""Display-only camera tiles. Readers publish a new array for every frame."""
from weakref import ref
import logging

import cv2
import numpy as np
from core.cameras import zone_rectangles
from core.regions import LABELS


def run_framing(engine, frames, balanced, zones, cancelled):
    """One check per distinct frame and detector setup, scoped to this request."""
    results, failed, cache = {}, set(), {}
    for index, frame in frames.items():
        if cancelled.is_set():
            break
        configured = zones.get(index, [])
        key = id(frame), tuple(map(tuple, configured)) if balanced else ()
        if key not in cache:
            try:
                cache[key] = engine.framing(frame, balanced, configured, include_regions=True)
            except Exception as error:
                # A camera backend or model failure must not discard the other checks.
                logging.getLogger(__name__).warning("Camera %d check failed (%s)", index, type(error).__name__)
                cache[key] = None
        if cache[key] is None:
            failed.add(index)
        else:
            results[index] = cache[key]
    return results, failed


class PreviewGrid:
    def __init__(self):
        self.clear()

    def clear(self):
        self.canvas = None
        self.count = 0
        self.sources = {}
        self.viewport = None

    def update(self,count,frames,viewport,failed=()):
        """Return True when the display needs repainting, including a disconnect."""
        if not frames:
            changed = self.viewport != viewport or self.canvas is not None
            self.clear()
            self.viewport = viewport
            return changed
        columns = min(2,count)
        if count != self.count:
            self.clear()
            self.count = count
            self.canvas = np.zeros((270*((count+1)//2),480*columns,3),np.uint8)
        changed = self.viewport != viewport
        self.viewport = viewport
        for index in range(1,count+1):
            source = frames.get(index)
            if index in self.sources:
                previous = self.sources[index]
                if source is None and previous is None:
                    continue
                if source is not None and previous is not None and previous() is source:
                    continue
            changed = True
            row,col = divmod(index-1,columns)
            tile = self.canvas[row*270:(row+1)*270,col*480:(col+1)*480]
            tile.fill(0)
            label = f"Camera {index}"
            if source is None:
                self.sources[index] = None
                label += " check failed" if index in failed else " offline"
            else:
                height,width = source.shape[:2]
                scale = min(480/width,270/height)
                w,h = max(1,int(width*scale)),max(1,int(height*scale))
                x,y = (480-w)//2,(270-h)//2
                cv2.resize(source,(w,h),dst=tile[y:y+h,x:x+w])
                self.sources[index] = ref(source)
            if count > 1 or source is None:
                cv2.putText(tile,label,(8,24),cv2.FONT_HERSHEY_SIMPLEX,.65,(0,0,0),4)
                cv2.putText(tile,label,(8,24),cv2.FONT_HERSHEY_SIMPLEX,.65,(255,255,255),2)
        return changed


def configuration_tip(camera, shape, regions, balanced, configured):
    """Suggest a padded zone around the largest cluster of undersized faces."""
    index = max(range(len(LABELS)), key=lambda i: regions.get(LABELS[i], {}).get("small", 0))
    cell = LABELS[index]
    if not regions.get(cell, {}).get("small"):
        return ""
    row, col = divmod(index, 4)
    zone = (max(0, min(64, 25*col-5)), (0,28,56)[row], 36,44)
    if not list(zone_rectangles(shape, [zone])):
        return "Increase camera resolution before adding zones."
    if any(tuple(item) == zone for item in configured):
        if not balanced:
            return f"Switch to Balanced to use the saved zone at {cell}."
        return f"{cell} still has small faces. Try higher resolution or a closer angle."
    line = ",".join(map(str, (camera, *zone)))
    return f"Small faces at {cell}. Try Balanced with zone {line}."


def framing_rows(count,results,balanced=False,zones=None,failed=()):
    for index in range(1,count+1):
        result = results.get(index)
        if result is None:
            yield index, "Check failed. Resume and retry." if index in failed else "Offline at check", False
            continue
        image,usable,total = result[:3]
        size = f"{image.shape[1]} × {image.shape[0]}"
        detail = f"{usable} of {total} usable" if total else "No faces detected"
        configured = (zones or {}).get(index,[])
        extra = sum(1 for _ in zone_rectangles(image.shape,configured)) if balanced else 0
        message = f"{detail}   ·   {size}"
        warning = False
        if configured and not balanced:
            message += "\nZones off in Fast mode"
            warning = True
        elif configured and extra<len(configured):
            message += f"\n{extra} of {len(configured)} extra zones used"
            warning = True
        elif extra:
            message += f"\n{extra} extra zones" if configured else f"\n{extra} automatic zones"
        if len(result) > 3:
            tip = configuration_tip(index, image.shape, result[3], balanced, configured)
            if tip:
                message += "\n" + tip
                warning = True
        yield index,message,bool(total and usable==total and not warning)
