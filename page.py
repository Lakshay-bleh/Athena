"""A photo of a page on a table, made straight as if seen from above."""
import shutil

def corners(im):
    """The four corners of the sheet: top left, top right, bottom right, bottom left. None when no sheet stands out."""
    import cv2, numpy as np
    k = 700 / max(im.shape[:2]); small = cv2.GaussianBlur(cv2.resize(im, None, fx=k, fy=k, interpolation=cv2.INTER_AREA), (5, 5), 0); area = small.shape[0] * small.shape[1]; best, most = None, .2 * area
    grey = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY); light = cv2.threshold(grey, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)[1]
    for mask in (cv2.morphologyEx(light, cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8)), cv2.dilate(cv2.Canny(grey, 40, 120), np.ones((5, 5), np.uint8))):
        for c in cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]:
            hull = cv2.convexHull(c); a = cv2.contourArea(hull)
            if a <= most: continue
            four = next((p for e in (.02, .03, .05, .07) for p in [cv2.approxPolyDP(hull, e * cv2.arcLength(hull, True), True)] if len(p) == 4), None)
            if four is None or not cv2.isContourConvex(four) or cv2.contourArea(four) < .9 * a: continue
            best, most = four.reshape(4, 2).astype(np.float32), a
    if best is None or most > .97 * area: return None   # the sheet fills the picture: nothing to cut away
    s, d = best.sum(1), best[:, 0] - best[:, 1]; out = np.float32([best[s.argmin()], best[d.argmax()], best[s.argmax()], best[d.argmin()]]) / k
    return out if len({tuple(p) for p in out.tolist()}) == 4 else None

def flat(im):
    import cv2, numpy as np
    q = corners(im)
    if q is None: return im
    far = lambda a, b: float(np.hypot(*(q[a] - q[b]))); w, h = round(max(far(0, 1), far(3, 2))), round(max(far(0, 3), far(1, 2)))
    if min(w, h) < 200: return im
    return cv2.warpPerspective(im, cv2.getPerspectiveTransform(q, np.float32([[0, 0], [w, 0], [w, h], [0, h]])), (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)

def save(photo, to):
    """A page that can't be made straight is kept as it was photographed."""
    import cv2
    im = cv2.imread(str(photo))
    if im is None or not cv2.imwrite(str(to), flat(im), [cv2.IMWRITE_JPEG_QUALITY, 92]): shutil.copyfile(photo, to)
