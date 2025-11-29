import socket
import threading
import time
import json
import heapq
from common import GameConfig, Action, ActionType, Clock

class GameServer:
    def __init__(self):
        self.server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.server_socket.bind((GameConfig.HOST, GameConfig.PORT))
        self.server_socket.listen(2)
        self.clients = {}  # player_id -> socket
        self.addresses = {} # player_id -> address
        self.action_queue = [] # Priority queue for actions (timestamp, action)
        self.lock = threading.Lock()
        self.running = True
        self.clock = Clock(drift_rate=0.0) # Server is the reference, no drift
        self.next_player_id = 1

    def start(self):
        print(f"Server started on {GameConfig.HOST}:{GameConfig.PORT}")
        print("Waiting for players...")
        
        while len(self.clients) < 2:
            client_sock, addr = self.server_socket.accept()
            player_id = self.next_player_id
            self.next_player_id += 1
            
            self.clients[player_id] = client_sock
            self.addresses[player_id] = addr
            print(f"Player {player_id} connected from {addr}")
            
            # Send initial config/ID to player
            init_data = json.dumps({'player_id': player_id, 'message': 'Connected'})
            client_sock.sendall(init_data.encode() + b'\n')
            
            threading.Thread(target=self.handle_client, args=(client_sock, player_id), daemon=True).start()

        print("Both players connected. Game starting!")
        threading.Thread(target=self.game_loop, daemon=True).start()
        
        # Keep main thread alive
        try:
            while self.running:
                time.sleep(1)
        except KeyboardInterrupt:
            self.stop()

    def handle_client(self, client_sock, player_id):
        buffer = ""
        while self.running:
            try:
                data = client_sock.recv(1024).decode()
                if not data:
                    break
                
                buffer += data
                while '\n' in buffer:
                    message, buffer = buffer.split('\n', 1)
                    if not message: continue
                    
                    try:
                        action_dict = json.loads(message)
                        action = Action.from_dict(action_dict)
                        self.process_action(action, player_id)
                    except json.JSONDecodeError:
                        print(f"Invalid JSON from Player {player_id}")
                        
            except ConnectionResetError:
                break
        
        print(f"Player {player_id} disconnected")
        del self.clients[player_id]
        self.stop()

    def process_action(self, action, player_id):
        # Simulate network latency (random delay before processing)
        # In a real scenario, latency happens on the wire. 
        # Here we just delay the processing logic slightly if we want to simulate "server receiving it late"
        # But the prompt says "Simulate network latency by adding artificial delays when sending actions"
        # So the client should probably delay sending, or we delay receiving.
        # Let's trust the timestamp in the action for ordering.
        
        if action.action_type == ActionType.SYNC_REQUEST:
            # Cristian's Algorithm: Server responds with its current time
            # T2 = Server Receive Time, T3 = Server Send Time
            # We can just send back T_server immediately.
            response = Action(
                ActionType.SYNC_RESPONSE, 
                0, # Server ID
                {'server_time': self.clock.get_time(), 'client_req_time': action.timestamp}
            )
            self.send_to_client(player_id, response)
            print(f"Sent time sync to Player {player_id}")
            return

        # For game actions, add to priority queue based on timestamp
        with self.lock:
            # We use a tuple (timestamp, counter, action) to ensure stability and avoid comparison errors
            # counter is needed if timestamps are identical
            heapq.heappush(self.action_queue, (action.timestamp, time.time(), action))
            print(f"Queued action from Player {player_id}: {action.action_type} at {action.timestamp:.4f}")

    def game_loop(self):
        while self.running:
            current_time = self.clock.get_time()
            
            # Process actions that are "ready" (older than current_time - buffer)
            # The buffer ensures we have received straggling packets from lagged clients
            
            ready_actions = []
            with self.lock:
                while self.action_queue:
                    # Peek at the oldest action
                    timestamp, _, action = self.action_queue[0]
                    
                    if current_time - timestamp >= GameConfig.BUFFER_TIME:
                        # This action is old enough to be considered "finalized" in order
                        heapq.heappop(self.action_queue)
                        ready_actions.append(action)
                    else:
                        # Oldest action is too new, wait
                        break
            
            if ready_actions:
                # Broadcast ordered actions to all clients
                # We can bundle them or send individually. Sending individually for simplicity.
                for action in ready_actions:
                    self.broadcast(action)
            
            time.sleep(0.01) # Tick rate

    def send_to_client(self, player_id, action):
        if player_id in self.clients:
            try:
                data = json.dumps(action.to_dict()) + '\n'
                self.clients[player_id].sendall(data.encode())
            except:
                print(f"Failed to send to Player {player_id}")

    def broadcast(self, action):
        for pid in list(self.clients.keys()):
            self.send_to_client(pid, action)

    def stop(self):
        self.running = False
        for sock in self.clients.values():
            sock.close()
        self.server_socket.close()

if __name__ == "__main__":
    server = GameServer()
    server.start()
