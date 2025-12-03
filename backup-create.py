#!/usr/bin/env python3
import os
import shutil
import datetime 
from datetime import datetime, timedelta
from pathlib import Path

# Create a zip backup of a folder
def create_backup(source_folder, backup_folder):
    # Creating a backup folder if it does not exist
    Path(backup_folder).mkdir(parents=True, exist_ok=True)
    
    # Create a backup filename with timestamp
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S") 
    folder_name = Path(source_folder).name
    backup_name = f"{folder_name}_backup_{timestamp}"
    backup_path = os.path.join(backup_folder, backup_name)
    
    print(f"\n Creating backup....")
    print(f" Source: {source_folder}")
    print(f" Destination: {backup_path}")
    
    # Create zip file
    shutil.make_archive(backup_path, 'zip', source_folder)
    # Get file size
    size_mb = os.path.getsize(f"{backup_path}.zip") / (1024 * 1024)
    print(f" backup was created: {size_mb:.2f} MB")
    return f"{backup_path}.zip" 

# Delete backups older than retention_days
def cleanup_old_backups(backup_folder, days_to_keep=7):
    print(f"\n Cleaning up older than {days_to_keep} days")
    
    cutoff_date = datetime.now() - timedelta(days=days_to_keep)
    deleted = 0
    
    # Find all zip files in the backup folder
    for file in Path(backup_folder).glob("*_backup_*.zip"):
        file_time =datetime.fromtimestamp(file.stat().st_mtime)
        if file_time < cutoff_date:
            file.unlink()
            deleted += 1
            print(f" Deleted: {file.name}")
            if deleted == 0:
                print(f"No old backups to be deleted")
            else: 
                print(f" Deleted {deleted} backups")

def list_backups(backup_folder):
    print(f"\n Available Backups:")  
    backups = sorted(Path(backup_folder).glob("*_backup_*.zip"), reverse=True)   
    if not backups: 
        print(" No backups found")
        return 
    for backup in backups:
        size_mb = backup.stat().st_size / (1024 * 1024)
        mod_time = datetime.fromtimestamp(backup.stat().st_mtime)
        age = (datetime.now() - mod_time).days
        print(f" {backup.name}")
        print(f" Size: {size_mb:.2f} MB | Age: {age} days")
        
if __name__ == "__main__":
    import sys
    if len(sys.argv) < 3:
        print("Simple Backup script")
        print("=" * 50)
        print("Usage: python backup.py <source_folder> <backup_folder>")
        print("\n Example:")
        print(" Python3 backup.py ~/Documents ~/Backups")
        print(" --list : List available backups")
        sys.exit(1)
        
    source = sys.argv[1]
    backup_dir = sys.argv[2]
    
    # Check listing backups
    if '--list' in sys.argv:
        if os.path.exists(backup_dir):
            list_backups(backup_dir)
        else:
            print(f"Backup folder '{backup_dir}' does not exist.")
        sys.exit(0)
    
    # Vwerify source folder exists
    if not os.path.exists(source):
        print(f"Source folder '{source}' does not exist.")
        sys.exit(1)
    
    # Create backup
    backup_file = create_backup(source, backup_dir)
    
    # Cleanup old backups
    cleanup_old_backups(backup_dir, days_to_keep=7)
    
    # Show all backups
    list_backups(backup_dir)
    
    print("\n Backup process completed.")