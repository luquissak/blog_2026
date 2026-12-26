import argparse
import sys
import os
from pathlib import Path
from dotenv import load_dotenv
from oauth2client import client, file as oauth_file, tools
import docx
from docx import Document
import html2text
from datetime import datetime
from googleapiclient.discovery import build # Importação extra necessária
from googleapiclient.http import MediaFileUpload, build_http # Importação extra necessária

load_dotenv()
BLOG_ID = os.getenv('BLOG_ID')
iso_string = datetime.now().isoformat()
custom_string = datetime.now().strftime('%Y-%m-%d') 
print(f"ISO Format: {iso_string}")
print(f"Folder Date Format: {custom_string}")

# Agora a pasta será "docao2026-04-07", o que é válido e organizado
OUTPUT_DIR = Path(f"docao_{custom_string}")
OUTPUT_DIR.mkdir(exist_ok=True)


def add_hyperlink(paragraph, text, url):
    part = paragraph.part
    r_id = part.relate_to(
        url, docx.opc.constants.RELATIONSHIP_TYPE.HYPERLINK, is_external=True)
    hyperlink = docx.oxml.shared.OxmlElement('w:hyperlink')
    hyperlink.set(docx.oxml.shared.qn('r:id'), r_id)
    new_run = docx.text.run.Run(docx.oxml.shared.OxmlElement('w:r'), paragraph)
    new_run.text = text
    hyperlink.append(new_run._element)
    paragraph._p.append(hyperlink)
    return hyperlink


def upload_to_drive(service_drive, folder_name, local_path):
    """Cria uma pasta no Drive e sobe os arquivos .docx"""
    
    # Criar a pasta no Drive
    folder_metadata = {
        'name': folder_name,
        'mimeType': 'application/vnd.google-apps.folder'
    }
    folder = service_drive.files().create(body=folder_metadata, fields='id').execute()
    folder_id = folder.get('id')
    print(f"Pasta '{folder_name}' criada no Drive com ID: {folder_id}")

    # Percorrer a pasta local e subir os arquivos
    for filename in os.listdir(local_path):
        if filename.endswith(".docx"):
            print(f"Enviando: {filename}...")
            file_metadata = {
                'name': filename,
                'parents': [folder_id]
            }
            media = MediaFileUpload(
                os.path.join(local_path, filename),
                mimetype='application/vnd.openxmlformats-officedocument.wordprocessingml.document'
            )
            service_drive.files().create(body=file_metadata, media_body=media).execute()
    
    return folder_id

def process_post(doc, post, post_day):
    """Adiciona o conteúdo do post ao documento especificado."""
    doc.add_heading(f"{post['title']} - {post_day}", level=1)
    p = doc.add_paragraph("")
    add_hyperlink(p, "Link original: " + post["url"], post["url"])

    text_content = html2text.html2text(post["content"])
    doc.add_paragraph(text_content + "\n")
    doc.add_page_break()  # Opcional: cada post em uma página nova?


def main(argv):
# 1. Definimos a lista de escopos (Blogger + Drive)
    # drive.file permite que o script acesse apenas os arquivos que ele mesmo criar
    SCOPES = [
        "https://www.googleapis.com/auth/blogger",
        "https://www.googleapis.com/auth/drive.file" 
    ]

    # 2. Autenticamos usando src/gcp/client_secrets.json (e token separado para os dois escopos)
    client_secrets = Path(__file__).resolve().parent / "gcp" / "client_secrets.json"
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        parents=[tools.argparser],
    )
    flags = parser.parse_args(argv[1:])

    flow = client.flow_from_clientsecrets(
        str(client_secrets),
        scope=SCOPES,
        message=tools.message_if_missing(str(client_secrets)),
    )
    storage = oauth_file.Storage("blogger_drive.dat")
    credentials = storage.get()
    if (
        credentials is None
        or credentials.invalid
        or not set(SCOPES).issubset(set(credentials.scopes or []))
    ):
        credentials = tools.run_flow(flow, storage, flags)

    http = credentials.authorize(http=build_http())
    service_blogger = build("blogger", "v3", http=http)

    # 3. Criamos o serviço do Drive usando a mesma conexão (http) do Blogger
    service_drive = build("drive", "v3", http=http)

    print("Conectado ao Blogger e ao Google Drive!")

    blogs_list = service_blogger.blogs().listByUser(userId="self").execute()
    docs = {}  # Dicionário para guardar os documentos de cada ano
    total_processed = 0

    for blog in blogs_list.get("items", []):
        print(f"Lendo posts de: {blog['name']}")
        request = service_blogger.posts().list(blogId=blog["id"])

        while request is not None:
            posts_doc = request.execute()
            for post in posts_doc.get("items", []):
                # Parsing da data de forma moderna (ISO 8601)
                dt = datetime.fromisoformat(
                    post["published"].replace('Z', '+00:00'))
                post_day = dt.strftime('%d/%m/%Y')
                year = dt.strftime('%Y')

                # Cria o documento do ano se ele ainda não existir no dicionário
                if year not in docs:
                    docs[year] = Document()
                    print(f"--- Iniciando arquivo para o ano {year} ---")

                process_post(docs[year], post, post_day)
                total_processed += 1
                print(f"Processado: {post['title']} ({year})")

            request = service_blogger.posts().list_next(request, posts_doc)

    # Salvando os arquivos (Uma única vez por ano!)
    print("\nFinalizando e salvando arquivos...")
    for year, doc in docs.items():
        filename = OUTPUT_DIR / f"Reflexoes_{year}_posts_content.docx"
        doc.save(str(filename))
        print(f"Salvo: {filename}")

    print(
        f"\nSucesso! {total_processed} posts organizados em {len(docs)} arquivos.")

    print("\n--- Iniciando sincronização com Google Drive para NotebookLM ---")
    folder_name_drive = f"Blog_Archive_{custom_string}"
    upload_to_drive(service_drive, folder_name_drive, str(OUTPUT_DIR))
    
    print("\nPronto! Agora é só conectar essa pasta no NotebookLM.")

if __name__ == "__main__":
    main(sys.argv)
