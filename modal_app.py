import modal
app=modal.App('shorts-autopilot')
image=modal.Image.debian_slim(python_version='3.12').apt_install('ffmpeg','fonts-noto-core','fonts-dejavu-core').pip_install('requests>=2.32,<3','fastapi>=0.115,<1','Pillow>=11,<13','cryptography>=44,<48','tzdata>=2024.1').add_local_python_source('worker')
secret=modal.Secret.from_name('shorts-config')
@app.function(image=image,secrets=[secret],cpu=2,memory=4096,timeout=1800,max_containers=1,schedule=modal.Cron('*/10 * * * *'))
def scheduled():
    from worker.service import tick
    return tick()
@app.function(image=image,secrets=[secret],cpu=2,memory=4096,timeout=1800,max_containers=1)
def manual(day):
    from worker.service import tick
    return tick(day)
@app.function(image=image,secrets=[secret],cpu=0.25,memory=512,timeout=120,max_containers=1)
@modal.asgi_app()
def web():
    from worker.service import make_api
    return make_api(lambda day:manual.spawn(day))
