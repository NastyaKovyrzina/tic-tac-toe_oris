import socket
import threading

HOST = '127.0.0.1'
PORT = 12345

clients = [] # список подключенных клиентов
clients_lock = threading.Lock() # сразу приготовили lock для того, чтобы изменять список АКТИВНЫХ клиентов
games = {}  # словарь для хранения игр: {player_name: {"opponent": opponent_name, "board": [...], "turn": "X"}}
waiting_player = None  #игрок, ожидающий оппонента
players = {}  #с помощью этого словаря можно будет по сокету узнать информацию об игроке (айди, его символ и имя). так удобнее чем делать это через games
game_id_numb = 0
avaliable_cells = [f'{l}{n}' for l in 'ABC' for n in '123']

def empty_board():
    return {f"{r}{c}": "" for r in "ABC" for c in "123"}

def board_info(board):
    parts = [f"{cell}:{val}" for cell, val in sorted(board.items()) if val]
    return "BOARD " + ",".join(parts) if parts else "BOARD"

def switch(sign):       #меняем крестик на нолик во время хода,и наоборот
    if sign == 'X':
        return 'O'
    else:
        return 'X'

def check_winner(board):
    lines = [
        ['A1','A2','A3'], ['B1','B2','B3'], ['C1','C2','C3'],  #строки
        ['A1','B1','C1'], ['A2','B2','C2'], ['A3','B3','C3'],  #столбцы
        ['A1','B2','C3'], ['A3','B2','C1']                     #диагонали
    ]
    for a,b,c in lines:
        if board[a] and board[a] == board[b] == board[c]:
            return board[a]
    if all(board[k] in ('X','O') for k in board):
        return 'DRAW'
    return None

#функция для отправки сообщения клиенту
def send_message(client, message):
    try:
        client.sendall(message.encode('utf-8'))
    except (ConnectionResetError, BrokenPipeError):
        print(f"[ОШИБКА] Не удалось отправить сообщение клиенту {client}")

#графика игрового поля
INNER = 19  

def _line(text):
    s = text or ""
    return f"║ {s:<{INNER}} ║"

def _cell(board, key):
    v = board.get(key, '')
    return v if v in ('X','O') else ' '

def draw_board(board, turn, my_symbol, opponent_name, chat_text=None):
    a1,a2,a3 = _cell(board,'A1'), _cell(board,'A2'), _cell(board,'A3')
    b1,b2,b3 = _cell(board,'B1'), _cell(board,'B2'), _cell(board,'B3')
    c1,c2,c3 = _cell(board,'C1'), _cell(board,'C2'), _cell(board,'C3')
    mine = " (Ваш ход!)" if turn == my_symbol else ""

    lines = []
    lines.append("╔" + "═"*INNER + "╗")
    lines.append(_line(" КРЕСТИКИ-НОЛИКИ "))
    lines.append("╠" + "═"*INNER + "╣")
    lines.append(_line("     1   2   3     "))
    lines.append(_line("   ┌───┬───┬───┐   "))
    lines.append(_line(f"A  │ {a1} │ {a2} │ {a3} │   "))
    lines.append(_line("   ├───┼───┼───┤   "))
    lines.append(_line(f"B  │ {b1} │ {b2} │ {b3} │   "))
    lines.append(_line("   ├───┼───┼───┤   "))
    lines.append(_line(f"C  │ {c1} │ {c2} │ {c3} │   "))
    lines.append(_line("   └───┴───┴───┘   "))
    lines.append(_line(""))
    lines.append(_line(f"Ход: {turn}{mine}"))
    lines.append(_line(f"Соперник: {opponent_name}"))
    if chat_text is not None:
        lines.append(_line(f"Чат: {chat_text}"))
    else:
        lines.append(_line("Чат:"))
    lines.append("╚" + "═"*INNER + "╝")
    return "\n".join(lines)


def handle_client(conn, addr):
    print(f"[НОВОЕ ПОДКЛЮЧЕНИЕ] {addr}")
    with clients_lock:
        clients.append(conn)  # добавляем клиента в общий список
    player_name = f"Player{addr[1]}"

    try:
        global waiting_player, players, games, game_id_numb  #используем глобальные переменные, а не создаем их локально
        x_conn = o_conn = None
        x_name = o_name = None
        new_board = None
        turn = None
        i_am_waiting = False

        with clients_lock: 
            if waiting_player is None: #если никого нет в ожидании, значит ожидать оппонента будет этот игрок
                waiting_player = {'conn': conn, 'addr': addr, 'name': player_name}
                i_am_waiting = True
            else:
                x_conn = waiting_player['conn']
                x_name = waiting_player['name']
                o_conn = conn
                o_name = player_name
                waiting_player = None  #очищаем очередь

                game_id_numb += 1
                game_id = str(game_id_numb)
                new_board = empty_board()
                turn = "X"  

                games[game_id] = {
                    'board': new_board,
                    'turn': turn,
                    'players': {'X': x_conn, 'O': o_conn},
                    'names': {'X': x_name, 'O': o_name}
                }
                players[x_conn] = {'game_id': game_id, 'symbol': 'X', 'name': x_name}
                players[o_conn] = {'game_id': game_id, 'symbol': 'O', 'name': o_name}

        if i_am_waiting:
            send_message(conn, "CHAT system:Ждём соперника...")
        else:
            send_message(x_conn, f"OPPONENT {o_name}")
            send_message(o_conn, f"OPPONENT {x_name}")
            msg_board = board_info(new_board)
            send_message(x_conn, msg_board)
            send_message(o_conn, msg_board)
            send_message(x_conn, f"TURN {turn}")
            send_message(o_conn, f"TURN {turn}")
            ui_x = draw_board(new_board, turn, 'X', o_name, chat_text=None)
            ui_o = draw_board(new_board, turn, 'O', x_name, chat_text=None)
            send_message(x_conn, ui_x)
            send_message(o_conn, ui_o)

        while True:
            data = conn.recv(1024).decode('utf-8')
            if not data:
                print(f"[ОТКЛЮЧЕНИЕ] Клиент {addr} закрыл соединение")
                break

            if data.startswith("MOVE"):  #команда MOVE
                try:
                    _, raw_cell = data.strip().split(maxsplit=1)
                except ValueError:
                    send_message(conn, "CHAT system:Используйте формат: MOVE A1")
                    continue
                cell = raw_cell.upper().strip()

                with clients_lock:
                    me = players.get(conn)
                    if not me:
                        sad_message = ("CHAT system:Вы пока не в игре")
                        to_send = [(conn, sad_message)]
                        me_game = None
                    else:
                        current_game_id = me['game_id']
                        gamer_symbol = me['symbol']      
                        game = games.get(current_game_id)
                        me_game = game

                if not me_game:
                    for c, messg in to_send:
                        for m in messg:
                            send_message(c, m)
                    continue

                with clients_lock:
                    board = me_game['board']
                    turn = me_game['turn']
                    if cell not in avaliable_cells:
                        send_message(conn, "CHAT system:Неверная клетка. Используйте A1..C3")
                        continue
                    if board[cell]:
                        send_message(conn, "CHAT system: Клетка занята")
                        continue
                    if turn != gamer_symbol:
                        send_message(conn, "CHAT system: Сейчас не ваш ход")
                        continue

                    board[cell] = gamer_symbol #сам ход
                    result = check_winner(board)

                    
                    opp_x = me_game['names']['O']
                    opp_o = me_game['names']['X']
                    ui_x = ui_o = None

                    if result in ('X','O'):
                        msg_board = board_info(board) + "\n"
                        x_conn = me_game['players']['X']
                        o_conn = me_game['players']['O']
                        current_turn = me_game['turn']
                        ui_x = draw_board(board, current_turn, 'X', opp_x, chat_text=None)
                        ui_o = draw_board(board, current_turn, 'O', opp_o, chat_text=None)
                        #удалим игру 
                        games.pop(current_game_id, None)
                    elif result == 'DRAW':
                        msg_board = board_info(board) + "\n"
                        x_conn = me_game['players']['X']
                        o_conn = me_game['players']['O']
                        current_turn = me_game['turn']
                        ui_x = draw_board(board, current_turn, 'X', opp_x, chat_text=None)
                        ui_o = draw_board(board, current_turn, 'O', opp_o, chat_text=None)
                        games.pop(current_game_id, None)
                    else:
                        me_game['turn'] = switch(turn)
                        msg_board = board_info(board) + "\n"
                        x_conn = me_game['players']['X']
                        o_conn = me_game['players']['O']
                        next_turn = me_game['turn']
                        ui_x = draw_board(board, next_turn, 'X', opp_x, chat_text=None)
                        ui_o = draw_board(board, next_turn, 'O', opp_o, chat_text=None)

                send_message(x_conn, msg_board)
                send_message(o_conn, msg_board)
                send_message(x_conn, ui_x)
                send_message(o_conn, ui_o)

                if result in ('X','O'):
                    send_message(x_conn, f"WIN {result}\n")
                    send_message(o_conn, f"WIN {result}\n")
                elif result == 'DRAW':
                    send_message(x_conn, "DRAW\n")
                    send_message(o_conn, "DRAW\n")
                else:
                    next_turn = switch(turn)
                    send_message(x_conn, f"TURN {next_turn}\n")
                    send_message(o_conn, f"TURN {next_turn}\n")

                continue

            elif data.startswith("CHAT"):  #команда CHAT
                parts = data.split(maxsplit=1)   #проверка на наличие текста после команды CHAT (что там не пусто)
                if len(parts) < 2:
                    send_message(conn, "CHAT system: Пустое сообщение")
                    continue
                text = parts[1].strip()
                if not text:
                    send_message(conn, "CHAT system: Пустое сообщение")
                    continue
        
                with clients_lock:
                    sms_for_send = (f'CHAT opponent: {text}')
                    me = players.get(conn)
                    if not me:
                        no_play_sms = ('CHAT system: Вы пока не в игре')
                    else:
                        current_game_id = me['game_id']
                        gamer_symbol = me['symbol']
                        me_game = games.get(current_game_id)
                        if not me_game:
                            ended_game_sms = ('CHAT system: Игра уже завершена')
                        else:
                            if gamer_symbol == 'X':
                                opponent_conn = me_game['players']['O']
                                other_sym = 'O'
                            else:
                                opponent_conn = me_game['players']['X']
                                other_sym = 'X'
                            sender_name = me_game['names'][gamer_symbol]
                            ui_for_opponent = draw_board(me_game['board'], me_game['turn'], other_sym, sender_name, chat_text=text)

                if not me:
                    send_message(conn, no_play_sms)
                elif not me_game:
                    send_message(conn, ended_game_sms)
                else:
                    send_message(opponent_conn, sms_for_send)
                    send_message(opponent_conn, ui_for_opponent)
                            
            elif data.startswith("STATUS"):  #команда STATUS
                with clients_lock:
                    me = players.get(conn)
                    if not me:
                        error_msg = "CHAT system: Вы пока не в игре"
                        msg_board = None
                        msg_turn = None
                        ui_me = None
                    else:
                        current_game_id = me['game_id']
                        game = games.get(current_game_id)
                        if not game:
                            error_msg = "CHAT system: Игра уже завершена"
                            msg_board = None
                            msg_turn = None
                            ui_me = None
                        else:
                            error_msg = None
                            msg_board = board_info(game['board'])
                            msg_turn = f"TURN {game['turn']}"
                            opp_sym = 'O' if me['symbol'] == 'X' else 'X'
                            opp_name = game['names'][opp_sym]
                            ui_me = draw_board(game['board'], game['turn'], me['symbol'], opp_name, chat_text=None)

                if error_msg:
                    send_message(conn, error_msg)
                else:
                    send_message(conn, msg_board)
                    send_message(conn, msg_turn)
                    send_message(conn, ui_me)

            elif data.lower() == "exit":
                print(f"[ОТКЛЮЧЕНИЕ] Клиент {addr} вышел из игры")
                break
            else:
                send_message(conn, "НЕИЗВЕСТНАЯ КОМАНДА")
    except ConnectionResetError:
        print(f"[ОТКЛЮЧЕНИЕ] Клиент {addr} отключился некорректно")
    finally:
        opponent_conn = None 

        with clients_lock:
            if conn in clients:
                clients.remove(conn)

            #если этот клиент стоял в ожидании то очистим очередь
            if waiting_player and waiting_player.get('conn') is conn:
                waiting_player = None
            me = players.pop(conn, None)

            #если игрок был в игре то закрыть игру и найти соперника
            if me:
                current_game_id = me.get('game_id')
                my_symbol = me.get('symbol')
                game = games.pop(current_game_id, None)  #удаляем запись игры

                if game:
                    opp_symbol = 'O' if my_symbol == 'X' else 'X'
                    opponent_conn = game['players'].get(opp_symbol)

                    if opponent_conn:
                        players.pop(opponent_conn, None)

        if opponent_conn:
            try:
                send_message(opponent_conn, "CHAT system: Соперник отключился. Игра завершена")
            except Exception:
                pass

        conn.close()


def start_server():
    server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    with server_socket:
        server_socket.bind((HOST, PORT))
        server_socket.listen()
        print(f"[SERVER RUNNING] {HOST}:{PORT}")
        while True:
            conn, addr = server_socket.accept()
            thread = threading.Thread(target=handle_client, args=(conn, addr))
            thread.start()

if __name__ == "__main__":
    start_server()