"""
End-to-end check on a small synthetic point cloud: server, upload, and processing.
Run with `python -m app.selftest`, or `LidarContourStudio --self-test` in packaged builds.
"""

import http.client
import json
import os
import sys
import tempfile
import threading
import time
import traceback
import zipfile


def _write_sample(path):
    import laspy
    import numpy as np
    import pyproj

    header = laspy.LasHeader(point_format=6, version="1.4")
    header.scales = [0.01, 0.01, 0.01]
    header.offsets = [355000, 2085000, 0]
    header.add_crs(pyproj.CRS.from_epsg(6438))  # NAD83(2011) / Florida East (ftUS)
    x, y = [a.ravel() for a in np.meshgrid(np.arange(0.5, 200), np.arange(0.5, 200))]
    las = laspy.LasData(header)
    las.x, las.y = 355000 + x, 2085000 + y
    las.z = 100 + x / 10  # Ramp from 100 to 120 ft
    las.classification = np.full(len(x), 2, dtype=np.uint8)
    las.write(path)


def _request(port, method, path, body=None, headers=None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
    try:
        conn.request(method, path, body, headers or {})
        res = conn.getresponse()
        return res.status, res.read(), res.headers
    finally:
        conn.close()


def _check(ok, message):
    if not ok:
        raise RuntimeError(message)
    print(f"[ok] {message}")


def _check_geopackage(path):
    from osgeo import ogr

    ds = ogr.Open(path)
    layer = ds.GetLayerByName("contours")
    elevations = sorted(feature.GetField("elevation") for feature in layer)
    srs = layer.GetSpatialRef()
    ok = elevations == [102.0 + 2 * i for i in range(9)] and srs is not None and "Florida East" in srs.GetName()
    layer = srs = ds = None  # Close, or Windows cannot delete the file
    _check(ok, "GeoPackage has the right contours and coordinate system")


def _run_checks(tmp):
    from urllib.parse import quote

    import uvicorn

    from app.server.main import app

    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=0, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.time() + 30
    while not server.started and thread.is_alive() and time.time() < deadline:
        time.sleep(0.05)
    _check(server.started, "server starts")
    port = server.servers[0].sockets[0].getsockname()[1]

    try:
        status, _, headers = _request(port, "GET", "/", headers={"Origin": "https://example.com"})
        _check(status == 200, "home page loads")
        _check("access-control-allow-origin" not in headers, "other websites cannot read responses")

        sample = os.path.join(tmp, "sample.laz")
        _write_sample(sample)
        uploads = os.path.join(tmp, "uploads")
        os.makedirs(uploads)
        with open(sample, "rb") as f:
            data = f.read()
        for name in ("../escape.laz", "..\\escape.laz"):
            body = (b'--b\r\nContent-Disposition: form-data; name="file"; filename="' + name.encode()
                    + b'"\r\nContent-Type: application/octet-stream\r\n\r\n' + data + b"\r\n--b--\r\n")
            status, reply, _ = _request(port, "POST", f"/api/upload?target_dir={quote(uploads)}", body,
                                        {"Content-Type": "multipart/form-data; boundary=b"})
            _check(status == 200, f"upload accepted: {reply.decode()[:80]}")
            _check(os.listdir(uploads) == ["escape.laz"] and not os.path.exists(os.path.join(tmp, "escape.laz")),
                   "upload stays in the target folder")

        out = os.path.join(tmp, "out")
        request = json.dumps({"file_path": os.path.join(uploads, "escape.laz"), "output_dir": out,
                              "selected_classes": [2]})
        status, reply, _ = _request(port, "POST", "/api/process", request, {"Content-Type": "application/json"})
        _check(status == 200, "job accepted")
        job_id = json.loads(reply)["job_id"]
        deadline = time.time() + 60
        while time.time() < deadline:
            job = json.loads(_request(port, "GET", f"/api/results/{job_id}")[1])
            if job["status"] != "processing":
                break
            time.sleep(0.1)
        _check(job["status"] == "completed", f"job completes ({job.get('error') or 'no error'})")
        contours = job["results"]["contour_meta"]
        _check(contours["total_contours"] == 9 and contours["index_contours"] == 1,
               f"contours are correct ({contours['total_contours']} total, {contours['index_contours']} index)")
        with zipfile.ZipFile(os.path.join(out, "contours_shapefile.zip")) as z:
            _check({"contours.shp", "contours.shx", "contours.dbf", "contours.prj"} <= set(z.namelist()),
                   "shapefile is complete")
        status, reply, _ = _request(port, "GET", f"/api/download/{job_id}/geopackage")
        _check(status == 200, "GeoPackage downloads")
        downloaded = os.path.join(tmp, "download.gpkg")
        with open(downloaded, "wb") as f:
            f.write(reply)
        _check_geopackage(downloaded)
        with open(os.path.join(out, "contours_wgs84.geojson")) as f:
            lon, lat = json.load(f)["features"][0]["geometry"]["coordinates"][0][:2]
        _check(-82.1 < lon < -81.8 and 29.9 < lat < 30.2, "map coordinates are in the right place")
    finally:
        server.should_exit = True
        thread.join(timeout=10)


def run():
    try:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            _run_checks(tmp)
    except Exception:
        traceback.print_exc()
        print("SELF-TEST FAILED")
        return 1
    print("SELF-TEST PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(run())
