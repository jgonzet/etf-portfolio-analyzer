from fastapi import FastAPI, UploadFile, File
import pandas as pd

app = FastAPI()


@app.get("/")
def root():
    return {"status": "ok"}


@app.post("/upload")
async def upload_csv(
    file: UploadFile = File(...)
):
    df = pd.read_csv(file.file)

    return {
        "columns": list(df.columns),
        "rows": df.to_dict(orient="records")
    }