"""Local Flask development server. It always uses the production route stack."""


def serve(port=8000,host="127.0.0.1"):
    from .webapp import create_app

    print(f"Touchline is running at http://{host}:{port}",flush=True)
    create_app().run(host=host,port=port,debug=False,threaded=True,use_reloader=False)
