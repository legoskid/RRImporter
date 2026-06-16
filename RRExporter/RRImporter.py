import argparse
import json
import os
import random
import string
import sys
from datetime import datetime
from urllib.parse import quote_plus

import requests

try:
    import blackboxprotobuf
except ImportError:
    blackboxprotobuf = None


SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
EXPECTED_UNITY_SCENE_ID = "a75f7547-79eb-47c6-8986-6767abcb4f92"
SESSION_UNITY_SCENE_ROOM_IDS = {}


class TeeFile:
    """A file-like object that writes to both a file and stdout."""

    def __init__(self, file_obj, stdout):
        self.file = file_obj
        self.stdout = stdout

    def write(self, data):
        self.file.write(data)
        self.stdout.write(data)
        self.file.flush()

    def flush(self):
        self.file.flush()
        self.stdout.flush()


def fail(message):
    print(f"ERROR: {message}")
    raise SystemExit(1)


def base_headers(token):
    return {
        "Authorization": f"Bearer {token}",
        "User-Agent": "BestHTTP",
    }


def request_json(method, url, token, body=None, content_type="application/x-www-form-urlencoded"):
    headers = base_headers(token)
    if body is not None:
        headers["Content-Type"] = content_type

    response = requests.request(method, url, data=body, headers=headers, timeout=120, verify=False)
    response.raise_for_status()

    try:
        return response.json()
    except json.JSONDecodeError as exc:
        raise ValueError(f"Non-JSON response from {url}: {response.text[:400]}") from exc


def load_single_json_object(folder_path):
    json_files = [
        os.path.join(folder_path, name)
        for name in os.listdir(folder_path)
        if name.lower().endswith(".json") and os.path.isfile(os.path.join(folder_path, name))
    ]

    if len(json_files) != 1:
        print(f"  Skipping folder '{folder_path}': expected exactly 1 JSON file, found {len(json_files)}")
        return None

    json_file = json_files[0]
    try:
        with open(json_file, "r", encoding="utf-8") as f:
            payload = json.load(f)
    except Exception as exc:
        print(f"  Skipping folder '{folder_path}': failed to parse JSON '{json_file}': {exc}")
        return None

    if isinstance(payload, list):
        payload = payload[0] if payload else {}

    if not isinstance(payload, dict):
        print(f"  Skipping folder '{folder_path}': top-level JSON is not an object")
        return None

    return payload


def build_multipart(parts, boundary):
    body = bytearray()
    boundary_bytes = boundary.encode("ascii")

    for part in parts:
        body.extend(b"--" + boundary_bytes + b"\r\n")
        body.extend(f"Content-Disposition: {part['content_disposition']}\r\n".encode("utf-8"))
        body.extend(f"Content-Type: {part['content_type']}\r\n".encode("utf-8"))
        body.extend(f"Content-Length: {len(part['data'])}\r\n\r\n".encode("ascii"))
        body.extend(part["data"])
        body.extend(b"\r\n")

    body.extend(b"--" + boundary_bytes + b"--\r\n")
    return bytes(body)


def upload_image_file(file_path, room_id, api_url, token):
    ext = os.path.splitext(file_path)[1].lower()
    if ext in (".jpg", ".jpeg"):
        img_content_type = "image/jpeg"
    elif ext == ".png":
        img_content_type = "image/png"
    else:
        raise ValueError(f"Unsupported image extension '{ext}' for {file_path}")

    with open(file_path, "rb") as f:
        image_data = f.read()

    boundary = f"BestHTTP_HTTPMultiPartForm_81C0FC30"
    meta = json.dumps(
        {
            "playerIds": None,
            "savedImageType": 1,
            "roomId": room_id,
            "playerEventId": 0,
            "accessibility": 0,
        },
        separators=(",", ":"),
    ).encode("utf-8")

    parts = [
        {
            "content_disposition": 'form-data; name="imgMeta"',
            "content_type": "text/plain; charset=utf-8",
            "data": meta,
        },
        {
            "content_disposition": f'form-data; name="image"; filename="file.bin"',
            "content_type": img_content_type,
            "data": image_data,
        },
    ]

    body = build_multipart(parts, boundary)
    url = f"{api_url.rstrip('/')}/api/images/v4/uploadsaved"
    headers = base_headers(token)
    headers["Content-Type"] = f"multipart/form-data; boundary=\"{boundary}\""

    response = requests.post(url, data=body, headers=headers, timeout=120, verify=False)
    response.raise_for_status()

    try:
        payload = response.json()
    except json.JSONDecodeError as exc:
        raise ValueError(f"Image upload returned non-JSON payload: {response.text[:400]}") from exc

    image_name = payload.get("ImageName")
    if not image_name:
        raise ValueError(f"Image upload JSON does not include ImageName: {payload}")
    return image_name


def upload_storage_file(file_path, storage_url, token, file_type, references=None):
    with open(file_path, "rb") as f:
        file_data = f.read()

    boundary = f"BestHTTP_HTTPMultiPartForm_F75AE890"
    parts = [   
        {
            "content_disposition": 'form-data; name="FileType"',
            "content_type": "text/plain; charset=utf-8",
            "data": str(file_type).encode("ascii"),
        },
        {
            "content_disposition": 'form-data; name="File"; filename="file.bin"',
            "content_type": "application/octet-stream",
            "data": file_data,
        },
    ]

    if references is not None:
        parts.append(
            {
                "content_disposition": 'form-data; name="References"',
                "content_type": "text/plain; charset=utf-8",
                "data": references.encode("utf-8"),
            }
        )

    body = build_multipart(parts, boundary)
    url = f"{storage_url.rstrip('/')}/upload"
    headers = base_headers(token)
    headers["Content-Type"] = f"multipart/form-data; boundary=\"{boundary}\""

    response = requests.post(url, data=body, headers=headers, timeout=120, verify=False)
    response.raise_for_status()

    try:
        payload = response.json()
    except json.JSONDecodeError as exc:
        raise ValueError(f"Storage upload returned non-JSON payload: {response.text[:400]}") from exc

    filename = payload.get("filename")
    if not filename:
        raise ValueError(f"Storage upload JSON does not include filename: {payload}")
    return filename


def _replace_strings_in_decoded_protobuf(value, mapping):
    if isinstance(value, str):
        return mapping.get(value, value)

    if isinstance(value, bytes):
        try:
            decoded = value.decode("utf-8")
        except UnicodeDecodeError:
            return value

        replacement = mapping.get(decoded, None)
        if replacement is not None:
            return replacement.encode("utf-8")
        return value

    if isinstance(value, list):
        return [_replace_strings_in_decoded_protobuf(item, mapping) for item in value]

    if isinstance(value, dict):
        return {key: _replace_strings_in_decoded_protobuf(item, mapping) for key, item in value.items()}

    return value


def replace_binary_strings(room_source_path, htr_mapping, output_tag):
    if blackboxprotobuf is None:
        raise RuntimeError(
            "blackboxprotobuf is required for protobuf-safe room edits. "
            "Install it with: py -m pip install blackboxprotobuf"
        )

    with open(room_source_path, "rb") as f:
        room_data = f.read()

    try:
        decoded_message, message_typedef = blackboxprotobuf.decode_message(room_data)
    except Exception as exc:
        raise ValueError(f"Failed to decode protobuf room file '{room_source_path}': {exc}") from exc

    updated_message = _replace_strings_in_decoded_protobuf(decoded_message, htr_mapping)

    try:
        replaced = blackboxprotobuf.encode_message(updated_message, message_typedef)
    except Exception as exc:
        raise ValueError(f"Failed to encode protobuf room file '{room_source_path}': {exc}") from exc

    output_name = f"edited_{output_tag}_{os.path.basename(room_source_path)}"
    output_path = os.path.join(SCRIPT_DIR, output_name)
    with open(output_path, "wb") as f:
        f.write(replaced)
    return output_path


def random_five_letters():
    return "".join(random.choice(string.ascii_letters) for _ in range(5))


def collect_subroom_scene_ids(selected_json):
    subrooms = selected_json.get("SubRooms")
    if not isinstance(subrooms, list):
        return []

    entries = []
    for index, subroom in enumerate(subrooms):
        if not isinstance(subroom, dict):
            continue
        entries.append(
            {
                "index": index,
                "name": subroom.get("Name"),
                "unity_scene_id": subroom.get("UnitySceneId"),
            }
        )
    return entries


def resolve_clone_room_id(selected_json, default_clone_room_id):
    scene_entries = collect_subroom_scene_ids(selected_json)
    if not scene_entries:
        return default_clone_room_id

    modified_entries = [
        entry
        for entry in scene_entries
        if entry["unity_scene_id"] is not None and entry["unity_scene_id"] != EXPECTED_UNITY_SCENE_ID
    ]
    if not modified_entries:
        return default_clone_room_id

    print("  UnitySceneId values found in SubRooms:")
    for entry in scene_entries:
        scene_id = entry["unity_scene_id"] if entry["unity_scene_id"] is not None else "<missing>"
        name = entry["name"] if entry["name"] else f"SubRoom[{entry['index']}]"
        if entry["unity_scene_id"] is None:
            status = "missing"
        elif entry in modified_entries:
            status = "modified"
        else:
            status = "expected"
        print(f"    - {name}: {scene_id} [{status}]")

    mapped_room_ids = [
        SESSION_UNITY_SCENE_ROOM_IDS.get(entry["unity_scene_id"])
        for entry in modified_entries
    ]
    if all(mapped_room_ids) and len(set(mapped_room_ids)) == 1:
        cached_room_id = mapped_room_ids[0]
        print(f"  Using cached clone room ID for modified UnitySceneId(s): {cached_room_id}")
        return cached_room_id

    while True:
        print("  One or more SubRooms use a modified UnitySceneId. Enter a new room ID to clone from:", end=" ")
        clone_room_id = input().strip()
        if clone_room_id:
            for entry in modified_entries:
                SESSION_UNITY_SCENE_ROOM_IDS[entry["unity_scene_id"]] = clone_room_id
            return clone_room_id
        print("  Room ID cannot be empty.")


def process_subfolder(subfolder_path, room_id, api_url, rooms_url, storage_url, token, current_save_format):
    print(f"    Subfolder: {subfolder_path}")

    htr_mapping = {}
    server_htr_filenames = []

    files = [
        os.path.join(subfolder_path, name)
        for name in os.listdir(subfolder_path)
        if os.path.isfile(os.path.join(subfolder_path, name))
    ]

    for file_path in files:
        lower = file_path.lower()
        file_name = os.path.basename(file_path)
        if lower.endswith(".htr"):
            try:
                uploaded_name = upload_storage_file(file_path, storage_url, token, file_type=2)
            except Exception as exc:
                print(f"      ERROR uploading HTR '{file_path}': {exc}")
                continue
            htr_mapping[file_name] = uploaded_name
            server_htr_filenames.append(uploaded_name)
            print(f"      Uploaded HTR: {file_name} -> {uploaded_name}")
        elif lower.endswith(".jpg") or lower.endswith(".jpeg") or lower.endswith(".png"):
            try:
                uploaded_image_name = upload_image_file(file_path, room_id, api_url, token)
                print(f"      Uploaded image: {file_name} -> {uploaded_image_name}")
            except Exception as exc:
                print(f"      ERROR uploading image '{file_path}': {exc}")

    room_files = [file_path for file_path in files if file_path.lower().endswith(".room")]
    if len(room_files) != 1:
        print(f"      Skipping subfolder: expected exactly 1 .room file, found {len(room_files)}")
        return None

    room_file = room_files[0]
    edit_tag = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    edited_room_path = replace_binary_strings(room_file, htr_mapping, edit_tag)
    print(f"      Edited room file saved: {edited_room_path}")

    references = ",".join(server_htr_filenames)
    try:
        uploaded_room_filename = upload_storage_file(
            edited_room_path,
            storage_url,
            token,
            file_type=1,
            references=references,
        )
    except Exception as exc:
        print(f"      ERROR uploading edited room file '{edited_room_path}': {exc}")
        return None

    print(f"      Uploaded room file: {uploaded_room_filename}")

    subroom_name = random_five_letters()
    create_subroom_url = f"{rooms_url.rstrip('/')}/rooms/{room_id}/subrooms"
    create_subroom_body = f"name={quote_plus(subroom_name)}"

    try:
        create_subroom_payload = request_json("POST", create_subroom_url, token, body=create_subroom_body)
    except Exception as exc:
        print(f"      ERROR creating subroom for room {room_id}: {exc}")
        return None

    value_obj = create_subroom_payload.get("value") if isinstance(create_subroom_payload, dict) else None
    subrooms = value_obj.get("SubRooms") if isinstance(value_obj, dict) else None
    if not isinstance(subrooms, list):
        print(f"      ERROR: create subroom response missing value.SubRooms: {create_subroom_payload}")
        return None

    target_subroom_id = None
    for subroom in subrooms:
        if isinstance(subroom, dict) and subroom.get("Name") == subroom_name:
            target_subroom_id = subroom.get("SubRoomId")
            break

    if target_subroom_id is None:
        print(f"      ERROR: could not find new subroom '{subroom_name}' in response")
        return None

    save_subroom_url = f"{rooms_url.rstrip('/')}/rooms/{room_id}/subrooms/{target_subroom_id}/data"
    if current_save_format in ("", "y"):
        save_subroom_body = json.dumps(
            {
                "UnityAssetId": None,
                "RoomData": {
                    "Filename": None,
                    "Hash": None,
                    "OwnershipProof": None,
                },
                "SubRoomData": {
                    "Filename": uploaded_room_filename,
                    "Hash": None,
                    "OwnershipProof": None,
                },
                "InventionUsage": "CAE=",
                "PersistenceVersion": 50,
                "Description": "",
                "AutoPublish": True,
            },
            separators=(",", ":"),
        )
        save_content_type = "application/json"
    else:
        save_subroom_body = f"filename={quote_plus(uploaded_room_filename)}&inventionUsage=CAE%3D"
        save_content_type = "application/x-www-form-urlencoded"

    try:
        _ = request_json("POST", save_subroom_url, token, body=save_subroom_body, content_type=save_content_type)
    except Exception as exc:
        print(f"      ERROR saving subroom {target_subroom_id} for room {room_id}: {exc}")
        return None

    print(f"      Subroom {target_subroom_id} updated.")
    return target_subroom_id


def process_selected_folder(selected_folder, clone_from_room_id, api_url, rooms_url, storage_url, token, current_save_format):
    print(f"\nProcessing selected folder: {selected_folder}")

    selected_json = load_single_json_object(selected_folder)
    if not selected_json:
        print("  Skipping folder: unable to load room JSON")
        return

    room_name = selected_json.get("Name")
    if not room_name:
        print("  Skipping folder: JSON object missing Name")
        return

    clone_from_room_id = resolve_clone_room_id(selected_json, clone_from_room_id)

    clone_url = f"{rooms_url.rstrip('/')}/rooms/{clone_from_room_id}/clone"
    clone_body = f"name={quote_plus(str(room_name))}"

    try:
        clone_payload = request_json("POST", clone_url, token, body=clone_body)
    except Exception as exc:
        print(f"  ERROR cloning room from {clone_from_room_id}: {exc}")
        return

    if not isinstance(clone_payload, dict) or clone_payload.get("success") is not True:
        print(f"  Skipping folder: clone response indicates failure: {clone_payload}")
        return

    value_obj = clone_payload.get("value")
    if not isinstance(value_obj, dict):
        print(f"  Skipping folder: clone response missing value object: {clone_payload}")
        return

    cloned_room_id = value_obj.get("RoomId")
    subrooms = value_obj.get("SubRooms")

    if cloned_room_id is None:
        print(f"  Skipping folder: clone response missing RoomId: {clone_payload}")
        return

    print(f"  Cloned room successfully. New RoomId: {cloned_room_id}")
    print(f"  Clone response SubRooms: {subrooms}")

    existing_subroom_ids = []
    if isinstance(subrooms, list):
        for sr in subrooms:
            if isinstance(sr, dict):
                sid = sr.get("SubRoomId")
                if sid is not None:
                    existing_subroom_ids.append(sid)
    print(f"  Noted {len(existing_subroom_ids)} existing subroom(s) to delete after import.")

    preferred_image = os.path.join(selected_folder, "image.jpg")
    if os.path.isfile(preferred_image):
        image_path = preferred_image
    else:
        fallback_images = [
            os.path.join(selected_folder, name)
            for name in os.listdir(selected_folder)
            if os.path.isfile(os.path.join(selected_folder, name))
            and (name.lower().endswith(".jpg") or name.lower().endswith(".jpeg") or name.lower().endswith(".png"))
        ]
        image_path = fallback_images[0] if fallback_images else None

    if image_path is not None:
        try:
            uploaded_image_name = upload_image_file(image_path, cloned_room_id, api_url, token)
            image_update_url = f"{rooms_url.rstrip('/')}/rooms/{cloned_room_id}/image"
            image_update_body = f"imageName={quote_plus(uploaded_image_name)}"
            _ = request_json("PUT", image_update_url, token, body=image_update_body)
            print(f"  Updated room image using: {image_path}")
        except Exception as exc:
            print(f"  ERROR uploading/updating room image for room {cloned_room_id}: {exc}")
    else:
        print("  No image.jpg/.jpeg/.png found in selected folder; skipping room image update.")

    description = selected_json.get("Description")
    if description is not None:
        description_url = f"{rooms_url.rstrip('/')}/rooms/{cloned_room_id}/description"
        description_body = f"description={quote_plus(str(description))}"
        try:
            _ = request_json("PUT", description_url, token, body=description_body)
            print("  Updated room description.")
        except Exception as exc:
            print(f"  ERROR updating room description for room {cloned_room_id}: {exc}")
    else:
        print("  Description missing in room JSON; skipping description update.")

    subfolders = [
        os.path.join(selected_folder, name)
        for name in os.listdir(selected_folder)
        if os.path.isdir(os.path.join(selected_folder, name))
    ]

    print(f"  Found {len(subfolders)} subfolder(s) to import.")
    sorted_subfolders = sorted(subfolders)
    new_subroom_ids = []
    for subfolder in sorted_subfolders:
        new_id = process_subfolder(subfolder, cloned_room_id, api_url, rooms_url, storage_url, token, current_save_format)
        new_subroom_ids.append(new_id)

    for sid in existing_subroom_ids:
        delete_url = f"{rooms_url.rstrip('/')}/rooms/{cloned_room_id}/subrooms/{sid}"
        try:
            response = requests.delete(delete_url, headers=base_headers(token), timeout=120, verify=False)
            response.raise_for_status()
            print(f"  Deleted original subroom {sid}.")
        except Exception as exc:
            print(f"  ERROR deleting original subroom {sid}: {exc}")

    selected_subrooms = selected_json.get("SubRooms") or []
    for i, new_id in enumerate(new_subroom_ids):
        if new_id is None:
            continue
        subroom_name = None
        if i < len(selected_subrooms) and isinstance(selected_subrooms[i], dict):
            subroom_name = selected_subrooms[i].get("Name")
        if not subroom_name:
            print(f"  No Name found for subfolder index {i}; skipping rename of subroom {new_id}.")
            continue
        modify_url = f"{rooms_url.rstrip('/')}/rooms/{cloned_room_id}/subrooms/{new_id}/modify"
        modify_body = f"name={quote_plus(str(subroom_name))}&accessibility=1&maxPlayers=12"
        try:
            _ = request_json("PUT", modify_url, token, body=modify_body)
            print(f"  Renamed subroom {new_id} to '{subroom_name}'.")
        except Exception as exc:
            print(f"  ERROR renaming subroom {new_id} to '{subroom_name}': {exc}")


def parse_args():
    parser = argparse.ArgumentParser(description="RRImporter")
    parser.add_argument("--token", help="Bearer token for authentication")
    parser.add_argument("--folder", help="Path to the root folder containing folders to import")
    parser.add_argument("--nameserver", help="NameServer URL")
    parser.add_argument("--clone-room-id", help="Room ID to clone from")
    parser.add_argument(
        "--current-save-format",
        dest="current_save_format",
        help='Use "CurrentSave format (mid 2022+)". Accepted values: y or n',
    )
    return parser.parse_args()


def prompt_if_missing(args):
    if args.token:
        token = args.token.strip()
    else:
        print("Enter your Bearer token: ", end="", flush=True)
        token = sys.stdin.readline().strip()
    if not token:
        fail("Bearer token cannot be empty.")

    if args.folder:
        root_folder = args.folder.strip().strip('"')
    else:
        root_folder = input("Enter the path to the folder: ").strip().strip('"')
    if not os.path.isdir(root_folder):
        fail(f"Folder not found: {root_folder}")

    if args.nameserver:
        nameserver_url = args.nameserver.strip()
    else:
        nameserver_url = input("Enter NameServer URL: ").strip()
    if not nameserver_url:
        fail("NameServer URL cannot be empty.")

    if args.clone_room_id:
        clone_room_id = str(args.clone_room_id).strip()
    else:
        clone_room_id = input("Enter Room ID to clone from: ").strip()
    if not clone_room_id:
        fail("Room ID to clone from cannot be empty.")

    if args.current_save_format:
        current_save_format = args.current_save_format.strip().lower()
    else:
        current_save_format = input('Use "CurrentSave format (mid 2022+)" Y/n: ').strip().lower()

    if current_save_format not in ("", "y", "n"):
        fail('CurrentSave format answer must be "Y" or "n".')

    return token, root_folder, nameserver_url, clone_room_id, current_save_format


def fetch_nameserver_urls(nameserver_url, token):
    payload = request_json("GET", nameserver_url, token)

    if isinstance(payload, list):
        payload = payload[0] if payload else {}

    if not isinstance(payload, dict):
        fail("NameServer response is not a JSON object.")

    api_url = payload.get("API")
    rooms_url = payload.get("Rooms")
    storage_url = payload.get("Storage")

    if not api_url or not rooms_url or not storage_url:
        fail(f"NameServer response missing API/Rooms/Storage values: {payload}")

    return api_url, rooms_url, storage_url


def main():
    print("=== RRImporter ===\n")
    #upload_storage_file("C:\\Users\\Administrator\\Documents\\sus\\92h0izdzodolblbuzgme7pptf.htr", "https://reloxa.xyz", "", file_type=2)#upload_image_file("C:\\Users\\Administrator\\Documents\\sus\\CubeGuys.Remastered\\image.jpg", 302, "https://reloxa.xyz", "")
    args = parse_args()

    token, root_folder, nameserver_url, clone_room_id, current_save_format = prompt_if_missing(args)
    print(f'CurrentSave format selected: {"Y" if current_save_format in ("", "y") else "n"} (currently informational only)')

    log_name = f"RRImporter_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
    log_path = os.path.join(SCRIPT_DIR, log_name)
    original_stdout = sys.stdout
    log_file = open(log_path, "w", encoding="utf-8")
    sys.stdout = TeeFile(log_file, original_stdout)

    try:
        print(f"Log file: {log_path}")
        api_url, rooms_url, storage_url = fetch_nameserver_urls(nameserver_url, token)
        print(f"Resolved URLs from NameServer -> API: {api_url}, Rooms: {rooms_url}, Storage: {storage_url}")

        selected_folders = [
            os.path.join(root_folder, name)
            for name in os.listdir(root_folder)
            if os.path.isdir(os.path.join(root_folder, name))
        ]
        print(f"Found {len(selected_folders)} selected folder(s) under: {root_folder}")

        for selected_folder in sorted(selected_folders):
            process_selected_folder(selected_folder, clone_room_id, api_url, rooms_url, storage_url, token, current_save_format)

        print("\nAll selected folders processed.")
    finally:
        sys.stdout = original_stdout
        log_file.close()
        print(f"Log saved to: {log_path}")


if __name__ == "__main__":
    main()
