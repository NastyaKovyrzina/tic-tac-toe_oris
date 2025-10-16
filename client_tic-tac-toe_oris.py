import socket
import threading

state_lock = threading.Lock()                      
BOARD_CELLS = [f'{r}{c}' for r in 'ABC' for c in '123'] 
board = {cell: '' for cell in BOARD_CELLS}

HOST = '127.0.0.1'
PORT = 12345

def receive_messages(sock):
    while True:
        try:
            data = sock.recv(1024).decode('utf-8')
            if not data:
                print("[ОТКЛЮЧЕНИЕ] Сервер закрыл соединение")
                break
            print("\n[СЕРВЕР]:", data, "\nВведите команду: ", end="")

        except ConnectionResetError:
            print("[ОТКЛЮЧЕНИЕ] Соединение разорвано сервером")
            break

def start_client():
    client_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    with client_socket:
        client_socket.connect((HOST, PORT))
        print("[ПОДКЛЮЧЕНИЕ] Подключено к серверу")
        threading.Thread(target=receive_messages, args=(client_socket,), daemon=True).start()
        while True:
            command = input("Введите команду (MOVE, CHAT, STATUS, exit): ").strip()
            if command.lower() == "exit":
                client_socket.sendall("exit".encode('utf-8'))
                print("[ВЫХОД] Вы отключились от сервера")
                break
            client_socket.sendall(command.encode('utf-8'))

if __name__ == "__main__":
    start_client()
