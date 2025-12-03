#!/usr/bin/env python3
"""
Database Backup Script
Backs up database, compresses to zip, manages retention, and reports size
"""

import os
import shutil
import zipfile
from datetime import datetime, timedelta
import subprocess
import sys

# Configuration
DB_HOST = os.getenv('DB_HOST', 'localhost')
DB_PORT = os.getenv('DB_PORT', '5432')
DB_NAME = os.getenv('DB_NAME', 'mydb')
DB_USER = os.getenv('DB_USER', 'postgres')
DB_PASSWORD = os.getenv('DB_PASSWORD', '')
DB_TYPE = os.getenv('DB_TYPE', 'postgres')  # postgres, mysql, or mongodb

# Use ~/db_backups by default instead of /var/backups
BACKUP_BASE_DIR = os.path.expanduser(os.getenv('BACKUP_DIR', '~/db_backups'))
RETENTION_DAYS = int(os.getenv('RETENTION_DAYS', '30'))


def create_timestamp():
    """Generate timestamp for backup naming"""
    return datetime.now().strftime('%Y%m%d_%H%M%S')


def get_folder_size_mb(folder_path):
    """Calculate folder size in megabytes"""
    total_size = 0
    for dirpath, dirnames, filenames in os.walk(folder_path):
        for filename in filenames:
            filepath = os.path.join(dirpath, filename)
            if os.path.exists(filepath):
                total_size += os.path.getsize(filepath)
    return total_size / (1024 * 1024)  # Convert bytes to MB


def backup_postgres(backup_folder):
    """Backup PostgreSQL database"""
    dump_file = os.path.join(backup_folder, f'{DB_NAME}.sql')
    
    env = os.environ.copy()
    if DB_PASSWORD:
        env['PGPASSWORD'] = DB_PASSWORD
    
    cmd = [
        'pg_dump',
        '-h', DB_HOST,
        '-p', DB_PORT,
        '-U', DB_USER,
        '-d', DB_NAME,
        '-F', 'p',  # Plain text format
        '-f', dump_file
    ]
    
    try:
        subprocess.run(cmd, env=env, check=True, capture_output=True, text=True)
        print(f"✓ PostgreSQL backup created: {dump_file}")
        return True
    except subprocess.CalledProcessError as e:
        print(f"✗ PostgreSQL backup failed: {e.stderr}")
        return False


def backup_mysql(backup_folder):
    """Backup MySQL database"""
    dump_file = os.path.join(backup_folder, f'{DB_NAME}.sql')
    
    cmd = [
        'mysqldump',
        '-h', DB_HOST,
        '-P', DB_PORT,
        '-u', DB_USER,
    ]
    
    if DB_PASSWORD:
        cmd.append(f'-p{DB_PASSWORD}')
    
    cmd.extend([
        '--single-transaction',
        '--routines',
        '--triggers',
        DB_NAME
    ])
    
    try:
        with open(dump_file, 'w') as f:
            subprocess.run(cmd, stdout=f, check=True, capture_output=False, text=True)
        print(f"✓ MySQL backup created: {dump_file}")
        return True
    except subprocess.CalledProcessError as e:
        print(f"✗ MySQL backup failed: {e}")
        return False


def backup_mongodb(backup_folder):
    """Backup MongoDB database"""
    cmd = [
        'mongodump',
        '--host', DB_HOST,
        '--port', DB_PORT,
        '--db', DB_NAME,
        '--out', backup_folder
    ]
    
    if DB_USER:
        cmd.extend(['--username', DB_USER])
    if DB_PASSWORD:
        cmd.extend(['--password', DB_PASSWORD])
    
    try:
        subprocess.run(cmd, check=True, capture_output=True, text=True)
        print(f"✓ MongoDB backup created: {backup_folder}")
        return True
    except subprocess.CalledProcessError as e:
        print(f"✗ MongoDB backup failed: {e.stderr}")
        return False


def create_backup():
    """Create database backup in a timestamped folder"""
    timestamp = create_timestamp()
    backup_folder = os.path.join(BACKUP_BASE_DIR, f'backup_{timestamp}')
    
    # Create backup directory
    os.makedirs(backup_folder, exist_ok=True)
    print(f"Created backup folder: {backup_folder}")
    
    # Perform database-specific backup
    if DB_TYPE.lower() == 'postgres':
        success = backup_postgres(backup_folder)
    elif DB_TYPE.lower() == 'mysql':
        success = backup_mysql(backup_folder)
    elif DB_TYPE.lower() == 'mongodb':
        success = backup_mongodb(backup_folder)
    else:
        print(f"✗ Unsupported database type: {DB_TYPE}")
        return None
    
    if not success:
        shutil.rmtree(backup_folder)
        return None
    
    return backup_folder, timestamp


def zip_backup(backup_folder, timestamp):
    """Compress backup folder to zip file"""
    zip_filename = f'backup_{timestamp}.zip'
    zip_path = os.path.join(BACKUP_BASE_DIR, zip_filename)
    
    print(f"Compressing backup to {zip_filename}...")
    
    with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
        for root, dirs, files in os.walk(backup_folder):
            for file in files:
                file_path = os.path.join(root, file)
                arcname = os.path.relpath(file_path, BACKUP_BASE_DIR)
                zipf.write(file_path, arcname)
    
    # Get zip file size in MB
    zip_size_mb = os.path.getsize(zip_path) / (1024 * 1024)
    print(f"✓ Backup compressed: {zip_filename} ({zip_size_mb:.2f} MB)")
    
    # Remove original backup folder after successful compression
    shutil.rmtree(backup_folder)
    print(f"✓ Removed uncompressed backup folder")
    
    return zip_path, zip_size_mb


def delete_old_backups():
    """Delete backups older than RETENTION_DAYS"""
    if not os.path.exists(BACKUP_BASE_DIR):
        return
    
    cutoff_date = datetime.now() - timedelta(days=RETENTION_DAYS)
    deleted_count = 0
    deleted_size = 0
    
    print(f"\nChecking for backups older than {RETENTION_DAYS} days...")
    
    for filename in os.listdir(BACKUP_BASE_DIR):
        if not filename.startswith('backup_') or not filename.endswith('.zip'):
            continue
        
        file_path = os.path.join(BACKUP_BASE_DIR, filename)
        
        # Get file modification time
        file_mtime = datetime.fromtimestamp(os.path.getmtime(file_path))
        
        if file_mtime < cutoff_date:
            file_size = os.path.getsize(file_path) / (1024 * 1024)
            os.remove(file_path)
            deleted_count += 1
            deleted_size += file_size
            print(f"✗ Deleted old backup: {filename} ({file_size:.2f} MB)")
    
    if deleted_count > 0:
        print(f"✓ Removed {deleted_count} old backup(s), freed {deleted_size:.2f} MB")
    else:
        print("✓ No old backups to delete")


def main():
    """Main backup workflow"""
    print("=" * 60)
    print(f"Database Backup Script - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 60)
    print(f"Database Type: {DB_TYPE}")
    print(f"Database Name: {DB_NAME}")
    print(f"Backup Directory: {BACKUP_BASE_DIR}")
    print(f"Retention Period: {RETENTION_DAYS} days")
    print("=" * 60)
    
    # Ensure backup base directory exists
    try:
        os.makedirs(BACKUP_BASE_DIR, exist_ok=True, mode=0o755)  # rwxr-xr-x permissions
    except (OSError, PermissionError) as e:
        print(f"✗ Cannot create backup directory: {e}")
        print(f"Please ensure you have write permissions for: {BACKUP_BASE_DIR}")
        print("You can also set a different backup directory using the BACKUP_DIR environment variable.")
        sys.exit(1)
    
    # Step 1: Create database backup
    print("\n[1/3] Creating database backup...")
    result = create_backup()
    if not result:
        print("✗ Backup failed!")
        sys.exit(1)
    
    backup_folder, timestamp = result
    
    # Step 2: Zip the backup folder
    print("\n[2/3] Compressing backup...")
    zip_path, zip_size_mb = zip_backup(backup_folder, timestamp)
    
    # Step 3: Delete old backups
    print("\n[3/3] Cleaning up old backups...")
    delete_old_backups()
    
    # Summary
    print("\n" + "=" * 60)
    print("BACKUP SUMMARY")
    print("=" * 60)
    print(f"Timestamp: {timestamp}")
    print(f"Backup File: {os.path.basename(zip_path)}")
    print(f"Size: {zip_size_mb:.2f} MB")
    print(f"Location: {zip_path}")
    print("=" * 60)
    print("✓ Backup completed successfully!")


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print("\n✗ Backup interrupted by user")
        sys.exit(1)
    except Exception as e:
        print(f"\n✗ Backup failed with error: {e}")
        sys.exit(1)
import os
import shutil
import zipfile
from datetime import datetime, timedeline
import subprocess
from pathlib import Path

# Configuration
DB_NAME = "your_database"
DB_USER = "db_user"
DB_PASS = "db_password"
BACKUP_DIR = "/path/to/backups"
MAX_AGE_DAYS = 30

def create_backup():
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_folder = f"{BACKUP_DIR}/db_backup_{timestamp}"
    os.makedirs(backup_folder, exist_ok=True)
    
    try:
        # Dump database (MySQL example)
        dump_file = f"{backup_folder}/{DB_NAME}.sql"
        cmd = f"mysqldump -u {DB_USER} -p{DB_PASS} {DB_NAME} > {dump_file}"
        subprocess.run(cmd, shell=True, check=True)
        
        # Create zip
        zip_path = f"{BACKUP_DIR}/db_backup_{timestamp}.zip"
        with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
            for root, _, files in os.walk(backup_folder):
                for file in files:
                    file_path = os.path.join(root, file)
                    zipf.write(file_path, os.path.basename(file_path))
        
        # Get size in MB
        size_mb = os.path.getsize(zip_path) / (1024 * 1024)
        print(f"Backup created: {zip_path} ({size_mb:.2f} MB)")
        
        # Cleanup
        shutil.rmtree(backup_folder)
        cleanup_old_backups()
        
    except Exception as e:
        print(f"Backup failed: {e}")

def cleanup_old_backups():
    cutoff = datetime.now() - timedelta(days=MAX_AGE_DAYS)
    for file in Path(BACKUP_DIR).glob("db_backup_*.zip"):
        file_time = datetime.fromtimestamp(file.stat().st_mtime)
        if file_time < cutoff:
            try:
                os.remove(file)
                print(f"Deleted old backup: {file}")
            except Exception as e:
                print(f"Error deleting {file}: {e}")

if __name__ == "__main__":
    create_backup()