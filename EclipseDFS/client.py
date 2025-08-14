import socket

def request_file_hash(host, port):
    client_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    client_socket.connect((host, port))
    print(f"Connected to server {host}:{port}")

    # Request file hash
    received_data = client_socket.recv(1024)
    file_hash = received_data.decode()
    print(f"Received file hash: {file_hash}")

    client_socket.close()

if __name__ == "__main__":
    SERVER_HOST = '127.0.0.1'
    SERVER_PORT = 12345
    request_file_hash(SERVER_HOST, SERVER_PORT)
