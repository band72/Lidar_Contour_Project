"""
File routes: browsing, searching, uploading, and native desktop dialogs.
"""

import datetime
import os
import shutil
import string
import subprocess
import sys
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, File, HTTPException, Query, UploadFile
from pydantic import BaseModel

router = APIRouter()


class OpenFolderRequest(BaseModel):
    path: str


class CreateFolderRequest(BaseModel):
    parent_path: str
    folder_name: str


class NativePickRequest(BaseModel):
    mode: str = "file"  # "file" or "folder"
    initial_path: Optional[str] = None


@router.get("/api/browse")
async def browse_filesystem(path: Optional[str] = None, mode: str = "all", show_hidden: bool = False, search: Optional[str] = None):
    """
    Enhanced Linux and cross-platform filesystem browser with breadcrumbs,
    quick system locations, search filtering, and rich file metadata.
    """
    if path and path.strip():
        expanded = os.path.expanduser(path.strip())
        if os.path.exists(expanded):
            target_dir = os.path.abspath(expanded)
            if not os.path.isdir(target_dir):
                target_dir = os.path.dirname(target_dir)
        else:
            parent = os.path.dirname(os.path.abspath(expanded))
            target_dir = parent if os.path.exists(parent) else os.getcwd()
    else:
        target_dir = os.getcwd()

    if not os.path.exists(target_dir) or not os.path.isdir(target_dir):
        target_dir = os.getcwd()

    # Determine parent directory
    candidate_parent = os.path.dirname(target_dir)
    parent_dir = candidate_parent if target_dir != os.path.abspath(os.sep) and candidate_parent != target_dir else None

    # Build clickable breadcrumb list (Windows + Linux + macOS safe)
    breadcrumbs = []
    drive, path_without_drive = os.path.splitdrive(os.path.normpath(target_dir))
    parts = [p for p in path_without_drive.split(os.sep) if p]

    if drive:
        # Windows drive root (e.g. C:\)
        accum = drive + os.sep
        breadcrumbs.append({"name": f"Drive ({drive})", "path": accum})
    else:
        # Unix/Linux root (/)
        accum = "/"
        breadcrumbs.append({"name": "Root (/)", "path": "/"})

    for part in parts:
        accum = os.path.join(accum, part)
        breadcrumbs.append({"name": part, "path": accum})

    # Standard Cross-Platform Quick Locations (Windows, Linux, macOS)
    home_dir = os.path.expanduser("~")
    quick_locations = [
        {"name": "Project Workspace", "path": os.getcwd(), "icon": "project"},
        {"name": "Outputs Folder", "path": os.path.join(os.getcwd(), "outputs"), "icon": "output"},
        {"name": "Downloads", "path": os.path.join(home_dir, "Downloads"), "icon": "downloads"},
        {"name": "Documents", "path": os.path.join(home_dir, "Documents"), "icon": "documents"},
        {"name": "Desktop", "path": os.path.join(home_dir, "Desktop"), "icon": "desktop"},
        {"name": "Home Directory", "path": home_dir, "icon": "home"},
    ]

    # Windows Drive Letters (C:, D:, E:, F:, etc.)
    if sys.platform.startswith("win"):
        for letter in string.ascii_uppercase:
            drive_path = f"{letter}:\\"
            if os.path.exists(drive_path):
                quick_locations.append({"name": f"Local Disk ({letter}:)", "path": drive_path, "icon": "drive"})
    else:
        # Linux & macOS roots
        quick_locations.append({"name": "File System (Root)", "path": "/", "icon": "root"})
        if os.path.exists("/media"):
            quick_locations.append({"name": "Media / USB Drives", "path": "/media", "icon": "media"})
        if os.path.exists("/mnt"):
            quick_locations.append({"name": "Mounts (/mnt)", "path": "/mnt", "icon": "mnt"})
        if os.path.exists("/Volumes"):
            quick_locations.append({"name": "Mac Volumes", "path": "/Volumes", "icon": "volumes"})

    quick_locations = [loc for loc in quick_locations if os.path.exists(loc["path"])]

    directories = []
    files = []

    try:
        entries = sorted(os.scandir(target_dir), key=lambda e: (not e.is_dir(), e.name.lower()))
        for entry in entries:
            try:
                # Hidden file filter
                if not show_hidden and entry.name.startswith("."):
                    continue

                # Search filter
                if search and search.strip():
                    if search.strip().lower() not in entry.name.lower():
                        continue

                stat = entry.stat()
                mod_time = datetime.datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M")

                if entry.is_dir():
                    try:
                        child_count = len([x for x in os.listdir(entry.path) if not x.startswith(".")])
                    except Exception:
                        child_count = 0

                    directories.append({
                        "name": entry.name,
                        "path": entry.path,
                        "child_count": child_count,
                        "modified": mod_time
                    })
                elif entry.is_file():
                    is_lidar = entry.name.lower().endswith((".las", ".laz"))
                    if mode == "folder":
                        continue
                    if mode == "file" and not is_lidar:
                        continue

                    sz_mb = round(stat.st_size / (1024 * 1024), 2)
                    files.append({
                        "name": entry.name,
                        "path": entry.path,
                        "size_mb": sz_mb,
                        "size_bytes": stat.st_size,
                        "is_lidar": is_lidar,
                        "modified": mod_time
                    })
            except (PermissionError, OSError):
                continue
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to list directory: {str(e)}")

    return {
        "current_path": target_dir,
        "parent_path": parent_dir,
        "breadcrumbs": breadcrumbs,
        "quick_locations": quick_locations,
        "directories": directories,
        "files": files
    }


@router.post("/api/upload")
async def upload_point_cloud(file: UploadFile = File(...), target_dir: Optional[str] = Query(None)):
    """Uploads a LAS/LAZ file from client device to workspace or target folder."""
    # Keep only the file name: a client-supplied path could write outside the target folder
    filename = os.path.basename((file.filename or "").replace("\\", "/"))
    if not filename.lower().endswith((".las", ".laz")):
        raise HTTPException(status_code=400, detail="Only .las and .laz point cloud files are allowed")

    if target_dir and os.path.exists(target_dir) and os.path.isdir(target_dir):
        upload_dir = os.path.abspath(target_dir)
    else:
        upload_dir = os.path.join(os.getcwd(), "inputs")
        os.makedirs(upload_dir, exist_ok=True)

    dest_path = os.path.join(upload_dir, filename)

    with open(dest_path, "wb") as buffer:
        while content := await file.read(1024 * 1024 * 10): # 10MB chunk
            buffer.write(content)

    file_size_mb = round(os.path.getsize(dest_path) / (1024 * 1024), 2)
    return {
        "status": "uploaded",
        "filename": filename,
        "path": dest_path,
        "size_mb": file_size_mb
    }


@router.post("/api/create-folder")
async def create_new_folder(req: CreateFolderRequest):
    """Creates a new subdirectory inside the specified parent folder."""
    if not req.folder_name or not req.folder_name.strip():
        raise HTTPException(status_code=400, detail="Folder name is required")

    parent = os.path.abspath(req.parent_path)
    if not os.path.exists(parent):
        raise HTTPException(status_code=404, detail="Parent directory does not exist")

    new_path = os.path.join(parent, req.folder_name.strip())
    try:
        os.makedirs(new_path, exist_ok=False)
        return {"status": "created", "path": new_path}
    except FileExistsError:
        raise HTTPException(status_code=400, detail="A folder with this name already exists")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to create folder: {str(e)}")


@router.post("/api/native-pick")
async def native_pick_dialog(req: NativePickRequest):
    """
    Opens the Linux/Desktop native file or folder picker dialog (Zenity, KDialog, or Tkinter).
    Returns the selected absolute path.
    """
    initial = os.path.abspath(req.initial_path) if req.initial_path and os.path.exists(req.initial_path) else os.getcwd()
    if not os.path.isdir(initial):
        initial = os.path.dirname(initial)

    # 1. Try Zenity (Native GNOME / Ubuntu file chooser)
    if shutil.which("zenity") and "DISPLAY" in os.environ:
        try:
            if req.mode == "folder":
                cmd = [
                    "zenity", "--file-selection", "--directory",
                    "--title=Select Output Destination Folder",
                    f"--filename={initial}/"
                ]
            else:
                cmd = [
                    "zenity", "--file-selection",
                    "--title=Select Input LiDAR Point Cloud (.las / .laz)",
                    "--file-filter=LiDAR Point Clouds (*.las *.laz) | *.las *.laz *.LAS *.LAZ",
                    "--file-filter=All Files | *",
                    f"--filename={initial}/"
                ]
            res = subprocess.run(cmd, capture_output=True, text=True)
            if res.returncode == 0 and res.stdout.strip():
                return {"status": "selected", "path": res.stdout.strip()}
            elif res.returncode == 1:
                return {"status": "cancelled", "path": None}
        except Exception:
            pass

    # 2. Try Tkinter fallback
    try:
        import tkinter as tk
        from tkinter import filedialog
        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)

        if req.mode == "folder":
            chosen = filedialog.askdirectory(initialdir=initial, title="Select Output Destination Folder")
        else:
            chosen = filedialog.askopenfilename(
                initialdir=initial,
                title="Select Input LiDAR Point Cloud (.las / .laz)",
                filetypes=[("LiDAR Point Clouds", "*.las *.laz *.LAS *.LAZ"), ("All Files", "*.*")]
            )
        root.destroy()

        if chosen:
            return {"status": "selected", "path": chosen}
        return {"status": "cancelled", "path": None}
    except Exception as e:
        return {"status": "error", "error": f"Native dialog unavailable: {str(e)}", "path": None}


@router.post("/api/open-folder")
async def open_system_folder(req: OpenFolderRequest):
    """Opens a folder in the local OS file manager (Linux, Windows, macOS)."""
    target = os.path.abspath(req.path)
    if not os.path.exists(target):
        os.makedirs(target, exist_ok=True)

    try:
        if sys.platform.startswith("linux"):
            subprocess.Popen(["xdg-open", target])
        elif sys.platform.startswith("win"):
            os.startfile(target)
        elif sys.platform.startswith("darwin"):
            subprocess.Popen(["open", target])
        return {"status": "opened", "path": target}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Could not open file manager: {str(e)}")


def find_system_lidar_files(search_base: Optional[str] = None) -> List[Dict[str, Any]]:
    """
    Fast recursive discovery of LAS/LAZ point clouds across standard
    Linux directories (Project, Downloads, Documents, Home, Media).
    """
    home = os.path.expanduser("~")
    if search_base and os.path.exists(search_base):
        roots = [os.path.abspath(search_base)]
    else:
        roots = [
            os.getcwd(),
            os.path.join(home, "Downloads"),
            os.path.join(home, "Documents"),
            home,
        ]
        if os.path.exists("/media"):
            roots.append("/media")

    found = []
    seen = set()

    for base in roots:
        if not os.path.exists(base):
            continue
        try:
            for root, dirs, filenames in os.walk(base, topdown=True):
                # Prune hidden directories, node_modules, and cache trees
                dirs[:] = [
                    d for d in dirs
                    if not d.startswith(".")
                    and d not in ("node_modules", "__pycache__", "venv", ".cache", "proc", "sys", "dev")
                ]
                # Depth limit relative to base
                depth = root[len(base):].count(os.sep)
                if depth >= 4:
                    dirs[:] = []

                for f in filenames:
                    if f.lower().endswith((".las", ".laz")):
                        full_p = os.path.abspath(os.path.join(root, f))
                        if full_p not in seen:
                            seen.add(full_p)
                            sz_mb = round(os.path.getsize(full_p) / (1024 * 1024), 2)
                            mod_time = datetime.datetime.fromtimestamp(os.path.getmtime(full_p)).strftime("%Y-%m-%d %H:%M")
                            found.append({
                                "name": f,
                                "directory": os.path.dirname(full_p),
                                "absolute_path": full_p,
                                "size_mb": sz_mb,
                                "modified": mod_time
                            })
        except Exception:
            continue

    found.sort(key=lambda x: x["size_mb"], reverse=True)
    return found


@router.get("/api/files")
async def list_available_files(directory: Optional[str] = None):
    """Lists LAS and LAZ files across workspace, Downloads, and Home."""
    files = find_system_lidar_files(search_base=directory)
    return {"directory": directory or os.getcwd(), "files": files}


@router.get("/api/search-lidar")
async def search_lidar_files(query: Optional[str] = None, directory: Optional[str] = None):
    """Deep recursive search for LAS and LAZ files matching query string."""
    files = find_system_lidar_files(search_base=directory)
    if query and query.strip():
        q = query.strip().lower()
        files = [f for f in files if q in f["name"].lower() or q in f["absolute_path"].lower()]
    return {"query": query, "total_found": len(files), "files": files}
