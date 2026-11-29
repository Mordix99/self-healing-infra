import logging
import subprocess

from flask import Flask, request

app = Flask(__name__)


logger = logging.getLogger(__name__)

@app.route('/alert', methods=['POST'])

def przyjmij_dane():
    dane = request.get_json(silent=True)
    if dane is None:
        logger.error("Nieprawidłowe dane JSON w żądaniu.")
        return {"status": "error", "message": "Nieprawidłowe dane JSON"}, 400
    
    logger.info(f'Otrzymano dane: {dane}')

    for alert in dane.get('alerts', []):
        alertname = alert.get('labels', {}).get('alertname')
        status = alert.get('status')
        logger.info(f'Przetwarzanie alertu: {alertname}')


        if alertname == "NginxReplicasLow" and status == "firing":
            logger.warning("Wykryto awarię typu NginxReplicasLow. Inicjuję procedurę naprawczą.")
            try:
                result = subprocess.run(["ansible-playbook", "remediate_nginx.yml",],check=True,  capture_output=True, text=True)
                logger.info(f"Wynik remediacji: {result.stdout}")
            except subprocess.CalledProcessError as e:
                    logger.error(f"Błąd podczas wykonywania playbooka: {e.stderr}")
                    return {"status": "error", "message": f"Błąd podczas wykonywania playbooka: {e.stderr}"}, 500
        else:
            logger.warning(f"Zignorowano nieznany alert: {alertname}")

    return {"status": "ok", "message": "Alert received successfully"}

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000)