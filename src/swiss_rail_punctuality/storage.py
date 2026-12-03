import os
from pathlib import Path

from azure.identity import DefaultAzureCredential
from azure.storage.blob import ContainerClient

ACCOUNT_URL = "https://swissrailyunus.blob.core.windows.net" 
CONTAINER = "processed" 

def _container():
    credential = os.environ.get("AZURE_SAS_TOKEN") or DefaultAzureCredential()  
    return ContainerClient(ACCOUNT_URL, CONTAINER, credential=credential)  
    


def exists(day: str) -> bool: 
    return _container().get_blob_client(f"{day}.parquet").exists() 


def upload(path: Path) -> None: 
    with path.open("rb") as f: 
        _container().upload_blob(path.name, f) 
        
