import os
import shutil
import datetime
import argparse
from PIL import Image, ImageTk
from PIL.ExifTags import TAGS
import imagehash
from tqdm import tqdm
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import threading
import queue

# --- Configuration ---
VIDEO_EXTENSIONS = ['.mp4', '.mov', '.avi', '.mkv', '.flv', '.wmv']
IMAGE_EXTENSIONS = ['.png', '.jpg', '.jpeg', '.gif', '.bmp', '.tiff']
OTHER_FILE_TYPES_FOLDER = "Other File Types"
NO_DATE_FOLDER = "no_date_found"

# --- Core Logic (Refactored from original script) ---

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

def process_file(source_path, dest_dirs, progress_queue):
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
    progress_queue.put(1)

def find_duplicate_images(directory, progress_queue):
    hashes = {}
    duplicates = {}
    
    all_image_paths = []
    for root, _, files in os.walk(directory):
        for file in files:
            if any(file.lower().endswith(ext) for ext in IMAGE_EXTENSIONS):
                all_image_paths.append(os.path.join(root, file))

    if not all_image_paths:
        return duplicates

    for filepath in all_image_paths:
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
        progress_queue.put(1)
    return duplicates

def move_duplicates_to_trash(duplicates, trash_dir, progress_queue):
    if not duplicates:
        return
    os.makedirs(trash_dir, exist_ok=True)
    
    files_to_move = []
    for file_list in duplicates.values():
        files_to_move.extend(file_list[1:])

    if not files_to_move:
        return

    for f in files_to_move:
        try:
            trash_filename = f"{datetime.datetime.now().strftime('%Y%m%d%H%M%S%f')}_{os.path.basename(f)}"
            shutil.move(f, os.path.join(trash_dir, trash_filename))
        except Exception:
            pass
        progress_queue.put(1)

# --- GUI Application ---

class PhotoOrganizerApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Photo Organizer & Duplicate Finder")
        self.root.geometry("600x700")

        self.source_dir = tk.StringVar()
        self.output_dir = tk.StringVar()
        self.duplicates = {}
        self.files_to_trash = []

        # --- UI Frames ---
        control_frame = ttk.Frame(root, padding="10")
        control_frame.pack(fill=tk.X)
        
        stats_frame = ttk.LabelFrame(root, text="Statistics", padding="10")
        stats_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)
        
        progress_frame = ttk.Frame(root, padding="10")
        progress_frame.pack(fill=tk.X)

        # --- Control Frame Widgets ---
        ttk.Button(control_frame, text="Select Source Directory", command=self.select_source).grid(row=0, column=0, padx=5, pady=5, sticky="ew")
        ttk.Label(control_frame, textvariable=self.source_dir, relief="sunken", padding=2).grid(row=0, column=1, padx=5, pady=5, sticky="ew")
        
        ttk.Button(control_frame, text="Select Output Directory", command=self.select_output).grid(row=1, column=0, padx=5, pady=5, sticky="ew")
        ttk.Label(control_frame, textvariable=self.output_dir, relief="sunken", padding=2).grid(row=1, column=1, padx=5, pady=5, sticky="ew")
        
        control_frame.columnconfigure(1, weight=1)

        self.run_button = ttk.Button(control_frame, text="Analyze Source Directory", command=self.start_analysis)
        self.run_button.grid(row=2, column=0, columnspan=2, padx=5, pady=10)

        # --- Statistics Frame Widgets ---
        self.stats_text = tk.Text(stats_frame, height=15, width=60, state="disabled", wrap="word")
        self.stats_text.pack(fill=tk.BOTH, expand=True)

        # --- Progress Frame Widgets ---
        self.progress_label = ttk.Label(progress_frame, text="Ready.")
        self.progress_label.pack(fill=tk.X)
        self.progress_bar = ttk.Progressbar(progress_frame, orient="horizontal", mode="determinate")
        self.progress_bar.pack(fill=tk.X, pady=5)

        self.trash_button = ttk.Button(progress_frame, text="Move Duplicates to Trash", command=self.start_trashing, state="disabled")
        self.trash_button.pack(pady=5)

        self.progress_queue = queue.Queue()

    def select_source(self):
        path = filedialog.askdirectory()
        if path:
            self.source_dir.set(path)
            self.run_button.config(state="normal")

    def select_output(self):
        path = filedialog.askdirectory()
        if path:
            self.output_dir.set(path)

    def update_stats(self, message):
        self.stats_text.config(state="normal")
        self.stats_text.insert(tk.END, message + "\n")
        self.stats_text.config(state="disabled")
        self.stats_text.see(tk.END)
        self.root.update_idletasks()

    def update_progress(self):
        try:
            while True:
                value = self.progress_queue.get_nowait()
                self.progress_bar['value'] += value
                self.root.update_idletasks()
        except queue.Empty:
            self.root.after(100, self.update_progress)
    
    def lock_controls(self, lock=True):
        state = "disabled" if lock else "normal"
        for child in self.root.winfo_children():
            if isinstance(child, ttk.Frame):
                for widget in child.winfo_children():
                    if isinstance(widget, (ttk.Button, ttk.Entry)):
                        widget.config(state=state)
        # Always keep trash button disabled until duplicates are found
        if not self.duplicates:
            self.trash_button.config(state="disabled")

    def start_analysis(self):
        source = self.source_dir.get()
        output = self.output_dir.get()

        if not source or not output:
            messagebox.showerror("Error", "Please select both source and output directories.")
            return

        if source == output:
            messagebox.showerror("Error", "Source and output directories cannot be the same.")
            return
            
        self.lock_controls(True)
        self.stats_text.config(state="normal")
        self.stats_text.delete(1.0, tk.END)
        self.stats_text.config(state="disabled")
        self.trash_button.config(state="disabled")

        threading.Thread(target=self.run_analysis_thread, args=(source, output)).start()
        self.root.after(100, self.update_progress)

    def run_analysis_thread(self, source, output):
        # --- Pre-Analysis Stats ---
        self.update_stats("---" + " Pre-Analysis ---")
        self.progress_label.config(text="Scanning source directory for initial stats...")
        
        all_files = []
        video_files = []
        image_files = []
        other_files = []
        total_size = 0

        for root, _, files in os.walk(source):
            for file in files:
                path = os.path.join(root, file)
                all_files.append(path)
                ext = os.path.splitext(file)[1].lower()
                if ext in VIDEO_EXTENSIONS:
                    video_files.append(path)
                elif ext in IMAGE_EXTENSIONS:
                    image_files.append(path)
                else:
                    other_files.append(path)
                try:
                    total_size += os.path.getsize(path)
                except OSError:
                    pass

        self.update_stats(f"Total files found: {len(all_files)}")
        self.update_stats(f"Total size: {total_size / (1024*1024):.2f} MB")
        self.update_stats(f"Image files: {len(image_files)}")
        self.update_stats(f"Video files: {len(video_files)}")
        self.update_stats(f"Other files: {len(other_files)}")
        self.update_stats("-" * 20)

        # --- Phase 1: Organize Files ---
        self.progress_label.config(text="Organizing files...")
        self.progress_bar['maximum'] = len(all_files)
        self.progress_bar['value'] = 0

        dest_dirs = {
            'photos_root': os.path.join(output, "Photos"),
            'no_date': os.path.join(output, NO_DATE_FOLDER),
            'videos': os.path.join(output, "Videos"),
            'other': os.path.join(output, "Other File Types")
        }
        for d in dest_dirs.values():
            os.makedirs(d, exist_ok=True)
            
        for f in all_files:
            process_file(f, dest_dirs, self.progress_queue)

        self.progress_label.config(text="Organization complete. Now finding duplicates...")
        
        # --- Phase 2: Find Duplicates ---
        dup_scan_paths = []
        for root, _, files in os.walk(output):
            for file in files:
                if any(file.lower().endswith(ext) for ext in IMAGE_EXTENSIONS):
                    dup_scan_paths.append(os.path.join(root, file))
        
        self.progress_bar['maximum'] = len(dup_scan_paths)
        self.progress_bar['value'] = 0
        self.duplicates = find_duplicate_images(output, self.progress_queue)

        # --- Post-Analysis Stats ---
        self.update_stats("---" + " Post-Analysis ---")
        num_duplicates = 0
        duplicate_size = 0
        self.files_to_trash = []
        if self.duplicates:
            for h, file_list in self.duplicates.items():
                # Keep the first file, trash the rest
                for f in file_list[1:]:
                    num_duplicates += 1
                    self.files_to_trash.append(f)
                    try:
                        duplicate_size += os.path.getsize(f)
                    except OSError:
                        pass
            
            self.update_stats(f"Duplicate images found: {num_duplicates}")
            self.update_stats(f"Potential space savings: {duplicate_size / (1024*1024):.2f} MB")
            self.trash_button.config(state="normal")
        else:
            self.update_stats("No duplicate images found.")

        output_size = 0
        for root, _, files in os.walk(output):
            for file in files:
                try:
                    output_size += os.path.getsize(os.path.join(root, file))
                except OSError:
                    pass
        self.update_stats(f"Final output size: {output_size / (1024*1024):.2f} MB")
        self.progress_label.config(text="Analysis complete!")
        self.lock_controls(False)

    def start_trashing(self):
        if not self.duplicates or not self.files_to_trash:
            messagebox.showinfo("Info", "No duplicates to move.")
            return

        if messagebox.askyesno("Confirm", f"Are you sure you want to move {len(self.files_to_trash)} files to the trash directory?"):
            self.lock_controls(True)
            self.trash_button.config(state="disabled")
            
            trash_dir = os.path.join(self.output_dir.get(), "trash")
            
            threading.Thread(target=self.run_trashing_thread, args=(trash_dir,)).start()
            self.root.after(100, self.update_progress)

    def run_trashing_thread(self, trash_dir):
        self.progress_label.config(text=f"Moving {len(self.files_to_trash)} duplicates to trash...")
        self.progress_bar['maximum'] = len(self.files_to_trash)
        self.progress_bar['value'] = 0

        move_duplicates_to_trash(self.duplicates, trash_dir, self.progress_queue)

        self.progress_label.config(text="Trashing complete.")
        self.update_stats(f"\n{len(self.files_to_trash)} duplicate files moved to '{trash_dir}'.")
        self.duplicates = {}
        self.files_to_trash = []
        self.lock_controls(False)


if __name__ == "__main__":
    root = tk.Tk()
    app = PhotoOrganizerApp(root)
    root.mainloop()
