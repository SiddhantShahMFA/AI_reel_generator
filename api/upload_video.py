import requests
import time
import os
from .config import BASE_URL, HEADERS

def create_index(index_name="highlight-reel-index"):
    """
    Creates a new index if it doesn't exist.
    """
    url = f"{BASE_URL}/indexes"
    data = {
        "index_name": index_name,
        "models": [
            {
                "model_name": "marengo3.0",
                "model_options": ["visual", "audio"]
            }
        ]
    }
    
    # Check if index already exists (this is a simplified check, usually we'd list indexes)
    # For now, let's just try to create it.
    response = requests.post(url, headers=HEADERS, json=data)
    
    if response.status_code == 201:
        return response.json()["_id"]
    elif response.status_code == 400 or response.status_code == 409: # Handle 409 conflict
         # Fallback: List indexes and find by name
        list_url = f"{BASE_URL}/indexes?page=1&page_limit=10"
        list_response = requests.get(list_url, headers=HEADERS)
        if list_response.status_code == 200:
            for index in list_response.json()["data"]:
                if index.get("index_name") == index_name or index.get("name") == index_name:
                    print(f"Index '{index_name}' already exists. Using existing ID: {index['_id']}")
                    return index["_id"]
        print(f"Error creating index: {response.text}")
        return None
    else:
        print(f"Error creating index: {response.text}")
        return None

def upload_video(file_path, index_id):
    """
    Uploads a video to the specified index.
    """
    url = f"{BASE_URL}/tasks"
    file_name = os.path.basename(file_path)
    
    with open(file_path, 'rb') as f:
        file_data = f.read()

    files = {
        'video_file': (file_name, file_data, 'application/octet-stream')
    }
    
    data = {
        'index_id': index_id,
        'language': 'en'
    }

    response = requests.post(url, headers=HEADERS, data=data, files=files)
    
    if response.status_code == 201:
        return response.json()["_id"]
    else:
        print(f"Error uploading video: {response.text}")
        return None

def wait_for_task(task_id):
    """
    Polls the task status until it is ready.
    """
    url = f"{BASE_URL}/tasks/{task_id}"
    
    while True:
        response = requests.get(url, headers=HEADERS)
        if response.status_code == 200:
            task_status = response.json()
            status = task_status.get("status")
            print(f"Task status: {status}")
            
            if status == "ready":
                return task_status.get("video_id")
            elif status == "failed":
                print("Task failed.")
                return None
            
            time.sleep(5)
        else:
            print(f"Error checking task status: {response.text}")
            return None
