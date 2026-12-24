"""
The full processing run shared by the CLI and the server:
inspect, build the DEM, generate contours, and write the report and PDAL pipeline.
"""

import os
from typing import Any, Callable, Dict, List, Optional

from app.core.contour_builder import generate_contours
from app.core.native_pipeline import inspect_lidar_file, process_point_cloud_to_dem
from app.core.pdal_pipeline import PDALPipelineBuilder
from app.core.reporter import generate_processing_report


def run_pipeline(
    input_path: str,
    output_dir: str,
    processing_params: Dict[str, Any],
    contour_interval: float = 2.0,
    index_multiplier: int = 5,
    cell_size: float = 2.0,
    selected_classes: Optional[List[int]] = None,
    bounding_box_latlon: Optional[Dict[str, float]] = None,
    elevation_min: Optional[float] = None,
    elevation_max: Optional[float] = None,
    outlier_removal: bool = True,
    inspect_meta: Optional[Dict[str, Any]] = None,
    progress_callback: Optional[Callable[[float, str], None]] = None
) -> Dict[str, Any]:
    """
    Processes one point cloud and writes every deliverable to output_dir.
    processing_params is recorded in the report. Pass inspect_meta to reuse an earlier inspection.
    """
    os.makedirs(output_dir, exist_ok=True)
    dem_path = os.path.join(output_dir, "dem.tif")

    if inspect_meta is None:
        inspect_meta = inspect_lidar_file(input_path)

    dem_meta = process_point_cloud_to_dem(
        input_path=input_path,
        output_dem_path=dem_path,
        bounding_box_latlon=bounding_box_latlon,
        elevation_min=elevation_min,
        elevation_max=elevation_max,
        selected_classes=selected_classes,
        cell_size=cell_size,
        outlier_removal=outlier_removal,
        progress_callback=progress_callback
    )

    contour_meta = generate_contours(
        dem_raster_path=dem_path,
        output_base_dir=output_dir,
        contour_interval=contour_interval,
        index_multiplier=index_multiplier,
        progress_callback=progress_callback
    )

    if progress_callback:
        progress_callback(98.0, "Compiling Engineering QA/QC & Limitations Report...")
    report_meta = generate_processing_report(
        inspect_meta=inspect_meta,
        dem_meta=dem_meta,
        contour_meta=contour_meta,
        processing_params=processing_params,
        output_dir=output_dir
    )

    # Equivalent PDAL pipeline, for reference
    bounds = dem_meta["bounds_native"]
    pdal = PDALPipelineBuilder(input_path)
    pdal.add_crop_box(bounds["min_x"], bounds["min_y"], bounds["max_x"], bounds["max_y"])
    pdal.add_elevation_filter(elevation_min, elevation_max)
    pdal.add_classification_filter(selected_classes or [])
    pdal_pipeline_path = pdal.save_pipeline(os.path.join(output_dir, "pdal_pipeline.json"))

    return {
        "inspect_meta": inspect_meta,
        "dem_meta": dem_meta,
        "contour_meta": contour_meta,
        "report_meta": report_meta,
        "dem_path": dem_path,
        "pdal_pipeline_path": pdal_pipeline_path
    }
