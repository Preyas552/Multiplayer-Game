import time
import random
import json
import threading

class GameConfig:
    HOST = '127.0.0.1'
    PORT = 5000
    SCREEN_WIDTH = 600
    SCREEN_HEIGHT = 400
    PLAYER_SIZE = 20
    BULLET_SIZE = 5
    PLAYER_SPEED = 5
    BULLET_SPEED = 10
    SYNC_INTERVAL = 5  # Seconds between sync requests
    BUFFER_TIME = 0.1  # Seconds to buffer actions on server for ordering

class ActionType:
    MOVE = 'move'
    SHOOT = 'shoot'
    SYNC_REQUEST = 'sync_req'
    SYNC_RESPONSE = 'sync_res'
    GAME_STATE = 'game_state'
    HIT = 'hit'

class Action:
    def __init__(self, action_type, player_id, payload, timestamp=None):
        self.action_type = action_type
        self.player_id = player_id
        self.payload = payload
        self.timestamp = timestamp if timestamp is not None else time.time()

    def to_dict(self):
        return {
            'action_type': self.action_type,
            'player_id': self.player_id,
            'payload': self.payload,
            'timestamp': self.timestamp
        }

    @staticmethod
    def from_dict(data):
        return Action(
            data['action_type'],
            data['player_id'],
            data['payload'],
            data['timestamp']
        )

class Clock:
    def __init__(self, drift_rate=0.0):
        """
        drift_rate: Percentage of drift. 
                    0.01 means 1% faster/slower than real time.
                    Positive = fast clock, Negative = slow clock.
        """
        self.start_time = time.time()
        self.offset = 0.0
        self.drift_rate = drift_rate
        self.last_real_time = self.start_time

    def get_time(self):
        """Returns the current 'local' time, including drift and offset."""
        current_real_time = time.time()
        elapsed = current_real_time - self.last_real_time
        
        # Apply drift to the elapsed time
        drifted_elapsed = elapsed * (1 + self.drift_rate)
        
        # We don't actually change system time, so we simulate the "reading" 
        # by keeping track of a virtual time accumulator if we wanted a continuous drift.
        # However, for simplicity in this simulation, we can just calculate:
        # Virtual Time = Real Time + Accumulated Drift + Offset
        
        # Let's track accumulated drift
        if not hasattr(self, 'accumulated_drift'):
            self.accumulated_drift = 0.0
            
        self.accumulated_drift += (drifted_elapsed - elapsed)
        self.last_real_time = current_real_time
        
        return current_real_time + self.accumulated_drift + self.offset

    def set_offset(self, offset):
        """Adjusts the clock by adding an offset (Cristian's Algorithm)."""
        self.offset = offset
        # Reset drift accumulation after sync? 
        # Usually sync corrects the absolute error. 
        # If we just change offset, we are correcting the current time.
        # The drift will continue to accumulate from this new point.
        # So we don't reset accumulated_drift, we just change offset 
        # such that get_time() returns the correct server time.
        
        # Actually, simpler way for Cristian's:
        # We want get_time() to equal server_time.
        # server_time = real_time + accumulated_drift + new_offset
        # new_offset = server_time - real_time - accumulated_drift
        # But usually we just store 'offset' as the difference between local and server.
        # Let's stick to: Local Time = System Time + Adjustment
        # Adjustment = Accumulated Drift + Sync Offset
        pass

    def update_offset(self, correction):
        self.offset += correction

    def get_drift_info(self):
        return f"Drift Rate: {self.drift_rate*100:.2f}%, Accum: {getattr(self, 'accumulated_drift', 0):.4f}s"
