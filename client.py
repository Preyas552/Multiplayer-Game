import socket
import threading
import time
import json
import random
import tkinter as tk
from common import GameConfig, Action, ActionType, Clock

class GameClient:
    def __init__(self):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.player_id = None
        self.running = True
        
        # Random drift: between -0.05% and +0.05% speed difference
        drift = random.uniform(-0.0005, 0.0005) 
        self.clock = Clock(drift_rate=drift)
        print(f"Client started with drift rate: {drift*100:.4f}%")
        
        self.last_dx = 1
        self.last_dy = 0
        
        self.other_players = {} # id -> pos (x, y)
        self.my_pos = [100, 100]
        self.bullets = [] # list of dicts {x, y, owner}
        
        self.gui_ready = False
        self.root = None
        self.canvas = None
        self.is_dead = False
        
    def connect(self):
        try:
            self.sock.connect((GameConfig.HOST, GameConfig.PORT))
            # Receive initial config
            data = self.sock.recv(1024).decode()
            config = json.loads(data)
            self.player_id = config['player_id']
            print(f"Connected as Player {self.player_id}")
            
            # Start threads
            threading.Thread(target=self.receive_loop, daemon=True).start()
            threading.Thread(target=self.sync_loop, daemon=True).start()
            
            self.start_gui()
            
        except ConnectionRefusedError:
            print("Could not connect to server. Is it running?")
            
    def start_gui(self):
        self.root = tk.Tk()
        self.root.title(f"Player {self.player_id} - Drift: {self.clock.drift_rate*100:.3f}%")
        self.canvas = tk.Canvas(self.root, width=GameConfig.SCREEN_WIDTH, height=GameConfig.SCREEN_HEIGHT, bg="white")
        self.canvas.pack()
        
        self.root.bind("<w>", lambda e: self.send_move(0, -1))
        self.root.bind("<s>", lambda e: self.send_move(0, 1))
        self.root.bind("<a>", lambda e: self.send_move(-1, 0))
        self.root.bind("<d>", lambda e: self.send_move(1, 0))
        self.root.bind("<space>", lambda e: self.send_shoot())
        
        self.gui_ready = True
        self.update_gui()
        self.root.mainloop()

    def update_gui(self):
        if not self.running: return
        
        self.canvas.delete("all")
        
        # Draw self
        x, y = self.my_pos
        self.canvas.create_oval(x, y, x+GameConfig.PLAYER_SIZE, y+GameConfig.PLAYER_SIZE, fill="blue")
        self.canvas.create_text(x, y-10, text=f"P{self.player_id} (You)")
        
        # Draw others
        for pid, pos in self.other_players.items():
            ox, oy = pos
            self.canvas.create_oval(ox, oy, ox+GameConfig.PLAYER_SIZE, oy+GameConfig.PLAYER_SIZE, fill="red")
            self.canvas.create_text(ox, oy-10, text=f"P{pid}")
            
        # Update and Draw bullets
        next_bullets = []
        for b in self.bullets:
            b['x'] += b['dx'] * GameConfig.BULLET_SPEED
            b['y'] += b['dy'] * GameConfig.BULLET_SPEED
            
            # Draw
            bx, by = b['x'], b['y']
            self.canvas.create_oval(bx, by, bx+GameConfig.BULLET_SIZE, by+GameConfig.BULLET_SIZE, fill="orange")
            
            # Check collision with self
            if b['owner'] != self.player_id and not self.is_dead:
                dist = ((bx - self.my_pos[0])**2 + (by - self.my_pos[1])**2)**0.5
                if dist < (GameConfig.PLAYER_SIZE + GameConfig.BULLET_SIZE):
                    print("I was hit!")
                    self.send_hit()
                    self.is_dead = True
            
            # Keep if on screen
            if 0 <= bx <= GameConfig.SCREEN_WIDTH and 0 <= by <= GameConfig.SCREEN_HEIGHT:
                next_bullets.append(b)
        self.bullets = next_bullets
        
        # Display Clock Info
        info = f"Local Time: {self.clock.get_time():.2f}\nOffset: {self.clock.offset:.4f}s\n{self.clock.get_drift_info()}"
        self.canvas.create_text(10, 10, anchor="nw", text=info)
        
        self.root.after(16, self.update_gui) # ~60 FPS

    def send_move(self, dx, dy):
        if self.is_dead: return
        self.last_dx = dx
        self.last_dy = dy
        
        # Simulate latency in sending
        time.sleep(random.uniform(0.01, 0.1)) 
        
        payload = {'dx': dx * GameConfig.PLAYER_SPEED, 'dy': dy * GameConfig.PLAYER_SPEED}
        action = Action(ActionType.MOVE, self.player_id, payload, timestamp=self.clock.get_time())
        self.send_action(action)

    def send_shoot(self):
        if self.is_dead: return
        time.sleep(random.uniform(0.01, 0.1))
        # Shoot in last moved direction, or default right if stationary/start
        dx, dy = self.last_dx, self.last_dy
        if dx == 0 and dy == 0: dx = 1
        
        payload = {'x': self.my_pos[0], 'y': self.my_pos[1], 'dx': dx, 'dy': dy}
        action = Action(ActionType.SHOOT, self.player_id, payload, timestamp=self.clock.get_time())
        self.send_action(action)

    def send_hit(self):
        action = Action(ActionType.HIT, self.player_id, {}, timestamp=self.clock.get_time())
        self.send_action(action)

    def send_action(self, action):
        try:
            data = json.dumps(action.to_dict()) + '\n'
            self.sock.sendall(data.encode())
        except:
            print("Error sending action")
            self.running = False

    def sync_loop(self):
        while self.running:
            # Cristian's Algorithm
            t0 = self.clock.get_time()
            req = Action(ActionType.SYNC_REQUEST, self.player_id, {}, timestamp=t0)
            self.send_action(req)
            
            time.sleep(GameConfig.SYNC_INTERVAL)

    def receive_loop(self):
        buffer = ""
        while self.running:
            try:
                data = self.sock.recv(1024).decode()
                if not data: break
                
                buffer += data
                while '\n' in buffer:
                    message, buffer = buffer.split('\n', 1)
                    if not message: continue
                    
                    try:
                        data_dict = json.loads(message)
                        action = Action.from_dict(data_dict)
                        self.handle_server_message(action)
                    except json.JSONDecodeError:
                        pass
            except:
                break

    def handle_server_message(self, action):
        if action.action_type == ActionType.SYNC_RESPONSE:
            # Cristian's Algorithm
            # T0 = Client Send Time (in payload as client_req_time, but we can also track it locally if we want strictly local T0)
            # Actually, the server sends back what we sent as timestamp.
            # T1 = Server Receive Time (approx server_time)
            # T2 = Server Send Time (server_time)
            # T3 = Client Receive Time (now)
            
            t3 = self.clock.get_time()
            t0 = action.payload['client_req_time']
            server_time = action.payload['server_time']
            
            rtt = t3 - t0
            # Estimated server time at T3 is server_time + RTT/2
            # But wait, server_time in payload is T2 (when server sent it).
            # So current server time ~ T2 + RTT/2
            
            estimated_server_time = server_time + (rtt / 2)
            error = estimated_server_time - t3
            
            # Update offset
            self.clock.update_offset(error)
            print(f"Sync: RTT={rtt:.4f}s, Correction={error:.4f}s")
            
        elif action.action_type == ActionType.MOVE:
            pid = action.player_id
            dx = action.payload['dx']
            dy = action.payload['dy']
            
            if pid == self.player_id:
                self.my_pos[0] += dx
                self.my_pos[1] += dy
            else:
                if pid not in self.other_players:
                    self.other_players[pid] = [100, 100]
                self.other_players[pid][0] += dx
                self.other_players[pid][1] += dy
                
        elif action.action_type == ActionType.SHOOT:
            print(f"Player {action.player_id} shot!")
            # Add bullet
            self.bullets.append({
                'x': action.payload['x'],
                'y': action.payload['y'],
                'dx': action.payload.get('dx', 1), # Default to right if missing
                'dy': action.payload.get('dy', 0),
                'owner': action.player_id
            })
            
        elif action.action_type == ActionType.HIT:
            pid = action.player_id
            print(f"Player {pid} was hit!")
            if pid == self.player_id:
                self.is_dead = True
                # Respawn after 2 seconds
                threading.Timer(2.0, self.respawn).start()
            else:
                # Mark other player as dead (maybe change color?)
                # For now, we don't have a specific "dead" state for others in the UI loop, 
                # but we can just print it.
                pass

    def respawn(self):
        self.is_dead = False
        self.my_pos = [100, 100]
        print("Respawned!")

if __name__ == "__main__":
    client = GameClient()
    client.connect()
