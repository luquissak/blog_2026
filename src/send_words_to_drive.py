import argparse
import os
from pathlib import Path
from oauth2client import client, file as oauth_file, tools
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload, build_http

def upload_to_drive(folder_path):
    # Reutiliza a autenticação com escopo do Drive gerada por send_posts_to_word.py
    scopes = ['https://www.googleapis.com/auth/drive.file']
    client_secrets = Path(__file__).resolve().parent / "gcp" / "client_secrets.json"
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        parents=[tools.argparser],
    )
    flags = parser.parse_args([])

    flow = client.flow_from_clientsecrets(
        str(client_secrets),
        scope=scopes,
        message=tools.message_if_missing(str(client_secrets)),
    )
    storage = oauth_file.Storage("blogger_drive.dat")
    credentials = storage.get()
    if (
        credentials is None
        or credentials.invalid
        or not set(scopes).issubset(set(credentials.scopes or []))
    ):
        credentials = tools.run_flow(flow, storage, flags)

    service = build("drive", "v3", http=credentials.authorize(http=build_http()))

    # 1. Cria a pasta no Drive (ou busca se já existir)
    file_metadata = {
        'name': 'Blog_Archive_2026',
        'mimeType': 'application/vnd.google-apps.folder'
    }
    folder = service.files().create(body=file_metadata, fields='id').execute()
    folder_id = folder.get('id')

    # 2. Faz o upload de cada .docx
    for filename in os.listdir(folder_path):
        if filename.endswith(".docx"):
            print(f"Subindo {filename} para o Drive...")
            file_metadata = {
                'name': filename,
                'parents': [folder_id]
            }
            media = MediaFileUpload(
                os.path.join(folder_path, filename),
                mimetype='application/vnd.openxmlformats-officedocument.wordprocessingml.document'
            )
            service.files().create(body=file_metadata, media_body=media, fields='id').execute()

    print(f"Sucesso! Todos os arquivos estão na pasta ID: {folder_id}")
    return folder_id

upload_to_drive("docao_2026-12-26")