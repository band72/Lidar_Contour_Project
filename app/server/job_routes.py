"""
Job routes: file inspection, background processing, progress streaming, and downloads.
"""

import asyncio
import json
import os
import uuid
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, BackgroundTasks, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field

from app.core.native_pipeline import inspect_lidar_file
from app.core.pipeline import run_pipeline

router = APIRouter()

# Global in-memory job registry
JOBS: Dict[str, Dict[str, Any]] = {}
JOB_QUEUES: Dict[str, asyncio.Queue] = {}


class InspectRequest(BaseModel):
    file_path: str = Field(..., description="Absolute or relative path to LAS/LAZ file")


class ProcessRequest(BaseModel):
    file_path: str = Field(..., description="Path to LAS/LAZ file")
    output_dir: Optional[str] = Field(None, description="Custom output destination folder")
    units: str = Field("ftUS", description="Target linear units: ftUS, ft, or m")
    contour_interval: float = Field(2.0, description="Contour interval in target units")
    index_multiplier: int = Field(5, description="Index contour multiplier (e.g. 5 for every 5th contour)")
    bounding_box_latlon: Optional[Dict[str, float]] = Field(None, description="Bounding area {min_lat, max_lat, min_lon, max_lon}")
    elevation_min: Optional[float] = Field(None, description="Minimum elevation cutoff")
    elevation_max: Optional[float] = Field(None, description="Maximum elevation cutoff")
    selected_classes: Optional[List[int]] = Field(None, description="List of ASPRS class codes to include (e.g. [2] for ground)")
    cell_size: float = Field(2.0, description="Raster DEM resolution in native units")
    outlier_removal: bool = Field(True, description="Enable statistical outlier filter")
    engine_preference: str = Field("auto", description="Processing engine: 'auto', 'native', or 'pdal'")


@router.post("/api/inspect")
async def inspect_file(req: InspectRequest):
    """Inspects a LAS/LAZ file and returns metadata, CRS, bounds, and class distribution."""
    if not os.path.exists(req.file_path):
        raise HTTPException(status_code=404, detail=f"File not found: {req.file_path}")

    try:
        meta = inspect_lidar_file(req.file_path)
        return meta
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Inspection failed: {str(e)}")


def run_pipeline_worker(job_id: str, req: ProcessRequest, loop: asyncio.AbstractEventLoop):
    """Background worker for LiDAR processing."""
    if req.output_dir and req.output_dir.strip():
        output_dir = os.path.abspath(req.output_dir.strip())
    else:
        output_dir = os.path.join(os.getcwd(), "outputs", job_id)
    os.makedirs(output_dir, exist_ok=True)

    def progress_callback(percentage: float, message: str):
        JOBS[job_id]["progress"] = round(percentage, 1)
        JOBS[job_id]["status_message"] = message
        JOBS[job_id]["logs"].append(f"[{round(percentage)}%] {message}")
        if job_id in JOB_QUEUES:
            loop.call_soon_threadsafe(
                JOB_QUEUES[job_id].put_nowait,
                {"type": "progress", "progress": round(percentage, 1), "message": message}
            )

    try:
        progress_callback(2.0, "Initializing LiDAR Contour Studio pipeline...")

        result = run_pipeline(
            input_path=req.file_path,
            output_dir=output_dir,
            processing_params=req.model_dump(),
            contour_interval=req.contour_interval,
            index_multiplier=req.index_multiplier,
            cell_size=req.cell_size,
            selected_classes=req.selected_classes,
            bounding_box_latlon=req.bounding_box_latlon,
            elevation_min=req.elevation_min,
            elevation_max=req.elevation_max,
            outlier_removal=req.outlier_removal,
            progress_callback=progress_callback
        )
        report_meta = result["report_meta"]

        progress_callback(100.0, "Processing completed successfully!")

        JOBS[job_id]["status"] = "completed"
        JOBS[job_id]["results"] = {
            "job_id": job_id,
            "output_dir": output_dir,
            "dem_meta": result["dem_meta"],
            "contour_meta": result["contour_meta"],
            "inspect_meta": result["inspect_meta"],
            "report_paths": report_meta,
            "wgs84_geojson_url": f"/api/contours-geojson/{job_id}",
            "files": {
                "geojson": os.path.join(output_dir, "contours.geojson"),
                "wgs84_geojson": os.path.join(output_dir, "contours_wgs84.geojson"),
                "shapefile_zip": os.path.join(output_dir, "contours_shapefile.zip"),
                "geopackage": os.path.join(output_dir, "contours.gpkg"),
                "dxf": os.path.join(output_dir, "contours.dxf"),
                "dem_tif": result["dem_path"],
                "report_html": report_meta["html_path"],
                "report_md": report_meta["markdown_path"],
                "report_json": report_meta["json_path"],
                "pdal_pipeline": result["pdal_pipeline_path"]
            }
        }

        if job_id in JOB_QUEUES:
            loop.call_soon_threadsafe(
                JOB_QUEUES[job_id].put_nowait,
                {"type": "completed", "results": JOBS[job_id]["results"]}
            )

    except Exception as e:
        JOBS[job_id]["status"] = "failed"
        JOBS[job_id]["error"] = str(e)
        progress_callback(100.0, f"Error: {str(e)}")
        if job_id in JOB_QUEUES:
            loop.call_soon_threadsafe(
                JOB_QUEUES[job_id].put_nowait,
                {"type": "error", "error": str(e)}
            )


@router.post("/api/process")
async def start_process(req: ProcessRequest, background_tasks: BackgroundTasks):
    """Starts asynchronous processing for the specified LAS/LAZ dataset."""
    if not os.path.exists(req.file_path):
        raise HTTPException(status_code=404, detail=f"Input file not found: {req.file_path}")

    job_id = str(uuid.uuid4())[:8]
    loop = asyncio.get_event_loop()

    JOBS[job_id] = {
        "job_id": job_id,
        "status": "processing",
        "progress": 0.0,
        "status_message": "Queued for processing...",
        "logs": [],
        "created_at": asyncio.get_event_loop().time()
    }
    JOB_QUEUES[job_id] = asyncio.Queue()

    background_tasks.add_task(run_pipeline_worker, job_id, req, loop)
    return {"job_id": job_id, "status": "processing"}


@router.get("/api/progress/{job_id}")
async def stream_progress(job_id: str):
    """SSE endpoint to stream real-time progress events."""
    if job_id not in JOBS:
        raise HTTPException(status_code=404, detail="Job not found")

    async def event_generator():
        # First send existing logs
        job = JOBS.get(job_id, {})
        for log in job.get("logs", []):
            yield f"data: {json.dumps({'type': 'log', 'message': log})}\n\n"

        queue = JOB_QUEUES.get(job_id)
        if not queue:
            yield f"data: {json.dumps({'type': 'status', 'status': job.get('status')})}\n\n"
            return

        while True:
            try:
                event = await asyncio.wait_for(queue.get(), timeout=30.0)
                yield f"data: {json.dumps(event)}\n\n"
                if event.get("type") in ("completed", "error"):
                    break
            except asyncio.TimeoutError:
                # Keep alive ping
                yield ": ping\n\n"
                if JOBS.get(job_id, {}).get("status") in ("completed", "failed"):
                    break

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@router.get("/api/results/{job_id}")
async def get_results(job_id: str):
    """Returns the job status and output deliverables."""
    if job_id not in JOBS:
        raise HTTPException(status_code=404, detail="Job not found")
    return JOBS[job_id]


@router.get("/api/contours-geojson/{job_id}")
async def get_contours_geojson(job_id: str):
    """Streams WGS84 GeoJSON for interactive Leaflet map preview."""
    job = JOBS.get(job_id)
    if not job or job.get("status") != "completed":
        raise HTTPException(status_code=404, detail="Contours not ready or job not found")

    wgs84_path = job["results"]["files"]["wgs84_geojson"]
    if not os.path.exists(wgs84_path):
        raise HTTPException(status_code=404, detail="WGS84 GeoJSON file missing")

    return FileResponse(wgs84_path, media_type="application/json")


@router.get("/api/download/{job_id}/{file_type}")
async def download_file(job_id: str, file_type: str):
    """Download deliverables: shapefile, geopackage, dxf, geojson, dem, report."""
    job = JOBS.get(job_id)
    if not job or job.get("status") != "completed":
        raise HTTPException(status_code=404, detail="Job not found or incomplete")

    files = job["results"]["files"]
    mapping = {
        "shapefile": (files["shapefile_zip"], f"contours_{job_id}_shp.zip", "application/zip"),
        "geopackage": (files["geopackage"], f"contours_{job_id}.gpkg", "application/geopackage+sqlite3"),
        "dxf": (files["dxf"], f"contours_{job_id}.dxf", "application/dxf"),
        "geojson": (files["geojson"], f"contours_{job_id}.geojson", "application/geo+json"),
        "wgs84_geojson": (files["wgs84_geojson"], f"contours_{job_id}_wgs84.geojson", "application/geo+json"),
        "dem": (files["dem_tif"], f"dem_{job_id}.tif", "image/tiff"),
        "report_html": (files["report_html"], f"report_{job_id}.html", "text/html"),
        "report_md": (files["report_md"], f"report_{job_id}.md", "text/markdown"),
        "report_json": (files["report_json"], f"report_{job_id}.json", "application/json"),
        "pdal_pipeline": (files["pdal_pipeline"], f"pipeline_{job_id}.json", "application/json"),
    }

    if file_type not in mapping:
        raise HTTPException(status_code=400, detail=f"Invalid file type: {file_type}")

    file_path, filename, media_type = mapping[file_type]
    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail=f"File not generated: {file_type}")

    return FileResponse(file_path, filename=filename, media_type=media_type)
