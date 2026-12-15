import modal
# Modal hosts only the lightweight dashboard + API + OAuth callbacks (fits the free credit).
# Heavy rendering runs on GitHub Actions (.github/workflows/autopilot.yml).
app=modal.App('shorts-autopilot')
image=(modal.Image.debian_slim(python_version='3.12')
       .pip_install('requests>=2.32,<3','fastapi>=0.115,<1','Pillow>=11,<13','cryptography>=44,<48','tzdata>=2024.1')
       .add_local_dir('public','/root/public')
       .add_local_dir('studio3d','/root/studio3d',ignore=['plans','render.mjs'])
       .add_local_python_source('worker'))
secret=modal.Secret.from_name('shorts-config')
google=modal.Secret.from_name('shorts-google')
b2=modal.Secret.from_name('shorts-b2')
github=modal.Secret.from_name('shorts-github')  # GITHUB_DISPATCH_TOKEN: instant render start
@app.function(image=image,secrets=[secret,google,b2,github],cpu=0.25,memory=512,timeout=120,max_containers=1)
@modal.asgi_app()
def web():
    from worker.service import make_api
    return make_api()
# Never commit secret values.
