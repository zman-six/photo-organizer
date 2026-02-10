import os
import argparse
from PIL import Image
from PIL.ExifTags import TAGS
import imagehash
import datetime
import shutil
import re
from tqdm import tqdm

# --- Configuration ---
VIDEO_EXTENSIONS = ['.mp4', '.mov', '.avi', '.mkv', '.flv', '.wmv']
IMAGE_EXTENSIONS = ['.png', '.jpg', '.jpeg', '.gif', '.bmp', '.tiff']
OTHER_FILE_TYPES_FOLDER = "Other File Types"
NO_DATE_FOLDER = "no_date_found"

# --- Helper Functions ---

def get_exif_data(image_path):
    try:
        with Image.open(image_path) as img:
            exif_data = img._getexif()
            if exif_data is not None:
                return {TAGS.get(tag, tag): value for tag, value in exif_data.items()}
    except Exception:
        pass
    return None

def get_date_taken(exif_data):
    if exif_data and 'DateTimeOriginal' in exif_data:
        try:
            dt_str = exif_data['DateTimeOriginal']
            return datetime.datetime.strptime(dt_str, '%Y:%m:%d %H:%M:%S')
        except (ValueError, TypeError):
            pass
    return None

def copy_file_with_unique_name(source_path, dest_dir, new_base_name=None):
    """Copies a file to a new directory, ensuring uniqueness."""
    original_extension = os.path.splitext(source_path)[1].lower()
    
    if not new_base_name:
        new_base_name = os.path.splitext(os.path.basename(source_path))[0]

    new_filename = f"{new_base_name}{original_extension}"
    new_path = os.path.join(dest_dir, new_filename)
    
    counter = 0
    while os.path.exists(new_path):
        counter += 1
        new_filename = f"{new_base_name}_{counter}{original_extension}"
        new_path = os.path.join(dest_dir, new_filename)
        
    try:
        shutil.copy2(source_path, new_path)
        return new_path
    except Exception:
        return None

def process_file(source_path, dest_dirs):
    """Determines file type and processes it accordingly."""
    ext = os.path.splitext(source_path)[1].lower()

    if ext in VIDEO_EXTENSIONS:
        copy_file_with_unique_name(source_path, dest_dirs['videos'])
    elif ext in IMAGE_EXTENSIONS:
        exif_data = get_exif_data(source_path)
        date_taken = get_date_taken(exif_data)
        
        if date_taken:
            new_base_name = date_taken.strftime('%Y-%m-%d_%H-%M-%S')
            dest_dir = os.path.join(dest_dirs['photos_root'], date_taken.strftime('%Y'), date_taken.strftime('%b').upper())
            os.makedirs(dest_dir, exist_ok=True)
            copy_file_with_unique_name(source_path, dest_dir, new_base_name)
        else:
            copy_file_with_unique_name(source_path, dest_dirs['no_date'])
    else:
        copy_file_with_unique_name(source_path, dest_dirs['other'])

def find_duplicate_images(directory):
    hashes = {}
    duplicates = {}
    
    all_image_paths = []
    for root, _, files in os.walk(directory):
        for file in files:
            if any(file.lower().endswith(ext) for ext in IMAGE_EXTENSIONS):
                all_image_paths.append(os.path.join(root, file))

    if not all_image_paths:
        return duplicates

    print(f"\nScanning {len(all_image_paths)} images for duplicates...")
    for filepath in tqdm(all_image_paths, desc="Hashing images", unit="img"):
        try:
            with Image.open(filepath) as img:
                h = str(imagehash.average_hash(img))
                if h in hashes:
                    if h not in duplicates:
                        duplicates[h] = [hashes[h]]
                    duplicates[h].append(filepath)
                else:
                    hashes[h] = filepath
        except Exception:
            pass
    return duplicates

def move_duplicates_to_trash(duplicates, trash_dir):
    if not duplicates:
        return
    os.makedirs(trash_dir, exist_ok=True)
    
    files_to_move = []
    for file_list in duplicates.values():
        files_to_move.extend(file_list[1:])

    if not files_to_move:
        return

    print(f"\nMoving {len(files_to_move)} duplicate files to trash directory: {trash_dir}")
    for f in tqdm(files_to_move, desc="Trashing duplicates", unit="file"):
        try:
            trash_filename = f"{datetime.datetime.now().strftime('%Y%m%d%H%M%S%f')}_{os.path.basename(f)}"
            shutil.move(f, os.path.join(trash_dir, trash_filename))
        except Exception:
            pass

def main():
    parser = argparse.ArgumentParser(description="Non-destructively organize media and find duplicates.")
    parser.add_argument("source_dir", help="The source directory to scan for media.")
    parser.add_argument("output_dir", help="The root directory for all organized output.")
    args = parser.parse_args()

    if not os.path.isdir(args.source_dir):
        print(f"Error: Source directory '{args.source_dir}' not found.")
        exit(1)

    # --- Setup Destination Directories ---
    dest_dirs = {
        'photos_root': os.path.join(args.output_dir, "Photos"),
        'no_date': os.path.join(args.output_dir, NO_DATE_FOLDER),
        'videos': os.path.join(args.output_dir, "Videos"),
        'other': os.path.join(args.output_dir, "Other File Types")
    }
    for d in dest_dirs.values():
        os.makedirs(d, exist_ok=True)

    # --- Phase 1: Organize Files ---
    all_files = []
    for root, _, files in os.walk(args.source_dir):
        for file in files:
            all_files.append(os.path.join(root, file))

    print(f"Organizing {len(all_files)} files from '{args.source_dir}' into '{args.output_dir}'...")
    for source_path in tqdm(all_files, desc="Organizing files", unit="file"):
        process_file(source_path, dest_dirs)

    print("\nOrganization phase complete.")

    # --- Phase 2: Find Duplicates ---
    # Scan the entire output directory for duplicates
    duplicates = find_duplicate_images(args.output_dir)

    # --- Phase 3: Report and Handle Duplicates ---
    if duplicates:
        print("\n--- Duplicate Images Found in Destination ---")
        for h, file_list in duplicates.items():
            print(f"\nHash: {h} (Found {len(file_list)} times)")
            for f in file_list:
                print(f"  - {f}")
        
        print("\n")
        try:
            choice = input("Do you want to move these duplicate files to trash? (y/n): ").lower()
            if choice == 'y':
                trash_dir = os.path.join(args.output_dir, "trash")
                move_duplicates_to_trash(duplicates, trash_dir)
        except (EOFError, KeyboardInterrupt):
            print("\nSkipping duplicate removal.")
    else:
        print("\nNo duplicate images found in the destination directory.")

if __name__ == "__main__":
    main()
