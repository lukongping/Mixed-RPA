import os,uvicorn
if __name__=='__main__':uvicorn.run('app.main:app',host=os.getenv('WORKFLOW_HOST','127.0.0.1'),port=int(os.getenv('WORKFLOW_PORT','8765')))
