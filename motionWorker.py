from PySide6.QtCore import QObject, Signal, Slot, QMutex, QWaitCondition
from queue import Queue
import serial
import threading

class Worker(QObject):
    finished = Signal()
    command_sent = Signal(str)
    response_received = Signal(str)
    motion_checked = Signal(str)
    final_position_received = Signal(str)
    error_occurred = Signal(str)

    def __init__(self, serial_port, parent=None):
        super(Worker, self).__init__(parent)
        self.serial_port = serial_port
        self.abort_flag = False
        self.command_queue = Queue()
        self.mutex = QMutex()
        self.wait_condition = QWaitCondition()

    def enqueue(self, command):
        """Enqueue a command to the stack."""
        self.mutex.lock()
        self.command_queue.put(command)
        self.command_sent.emit(f"Command enqueued: {command}")
        self.mutex.unlock()

    def dequeue(self):
        """Dequeue a command from the stack."""
        with self.lock:
            if not self.command_queue.empty():
                cmd = self.command_queue.get()
                self.command_sent.emit(f"Command dequeued: {cmd}")
                return cmd
            else:
                self.command_sent.emit("No commands in queue.")
                return None

    def execute_commands(self):
        """Execute commands from the queue."""
        try: 
            while not self.command_queue.empty():
                #check for abort flag
                self.mutex.lock()   
                if self.abort_flag:
                    self.command_queue.queue.clear()  # Clear the queue if aborted
                    self.send_command('2 t 0')
                    self.command_sent.emit("Move aborted.")
                    self.mutex.unlock()
                    break
                # Dequeue and send command
                cmd = self.command_queue.get()
                self.mutex.unlock()
                if cmd:
                    response = self.send_command(cmd)
                    if response:
                        self.response_received.emit(f"Response: {response}")
            #Check motion status
            self.check_motion()
            final_position = self.send_command('2 g r0x32')
            self.final_position_received.emit(f"Final Position: {final_position}")
        except serial.SerialException as e:
            self.error_occurred.emit(f"Error: {str(e)}")
        finally:
            self.finished.emit()

    def send_command(self, command):
        """Send a command to the serial port."""
        try:
            self.serial_port.write((command + '\r').encode())
            self.command_sent.emit(f"Sending command: {command}")
            response = self.serial_port.readline().decode().strip()
            self.response_received.emit(f"Received response: {response}")
            return response
        except serial.SerialException as e:
            self.error_occurred.emit(f"Error sending command: {e}")
            return ""

    def check_motion(self):
        """Check if the motion is complete."""
        iteration_count = 0
        max_iterations = 100
        while iteration_count < max_iterations:
            self.mutex.lock()
            if self.abort_flag:
                self.send_command('2 t 0')
                self.motion_checked.emit("Move aborted.")
                self.mutex.unlock()
                break
            self.mutex.unlock()
            res = self.send_command('2 g r0xa0')
            val = res[2:]
            if val.isnumeric():
                if ((int(val)) & (1 << 27) == 0):
                    self.motion_checked.emit("Not moving or move done!\n")
                    break
                else:
                    self.motion_checked.emit("In motion\r")
            else:
                self.motion_checked.emit(f"Error: {res}. Couldn't check motion")
                break
            iteration_count += 1

    @Slot()
    def abort(self):
        """Abort the current motion."""
        print(f"Running abort_move...")
        self.mutex.lock()
        self.abort_flag = True
        self.command_queue.queue.clear()  # Clear the queue
        self.command_queue.put('2 t 0')  # Add stop command
        self.command_sent.emit("Abort command enqueued.")  # Notify UI
        self.mutex.unlock()

    def relative_move(self, cmds):
        self.abort_flag = False
        try: 
            for cmd in cmds:
                self.enqueue(cmd)
            self.execute_commands()
            final_position = self.send_command('2 g r0x32')
            self.final_position_received.emit(f"Final Position: {final_position}")
        except serial.SerialException as e:
             self.error_occurred.emit(f"Error: {str(e)}")
        self.finished.emit()
                    
    # def test_move(self):
    #     self.abort_flag = False  # Reset the abort flag
    #     cmds = [
    #         '2 g r0x32',       # Initial position
    #         '2 s r0x24 21',     # Desired state to "traj. generator drives position loop"
    #         '2 s r0xc8 0x100',  # Trapezoidal relative move (same as 256)
    #         '2 s r0xca 10000', # Position (1000 counts = 1 mm)
    #         '2 s r0xcb 10000',   # Velocity (Max: 20000 counts/s)
    #         '2 s r0xcc 20000',  # Acceleration
    #         '2 s r0xcd 20000',  # Deceleration
    #         '2 t 1'             # Execute trajectory
    #     ]
    #     try:
    #         for cmd in cmds:
    #             if self.abort_flag:
    #                 self.send_command('2 t 0')
    #                 self.command_sent.emit("Move aborted.")
    #                 break
    #             self.send_command(cmd)
    #         self.check_motion()
    #         final_position = self.send_command('2 g r0x32')
    #         self.final_position_received.emit(f"Final Position: {final_position}")
    #     except serial.SerialException as e:
    #         self.error_occurred.emit(f"Error: {str(e)}")
    #     self.finished.emit()


    # def relative_move(self, cmds):
    #     self.abort_flag = False
    #     try:
    #         for cmd in cmds:
    #             if self.abort_flag:
    #                 self.send_command('2 t 0')
    #                 self.command_sent.emit("Move aborted.")
    #                 break
    #             self.send_command(cmd)
    #         self.check_motion()
    #         final_position = self.send_command('2 g r0x32')
    #         self.final_position_received.emit(f"Final Position: {final_position}")
    #     except serial.SerialException as e:
    #         self.error_occurred.emit(f"Error: {str(e)}")
    #     self.finished.emit()
        

    # def send_command(self, command):
    #     try:
    #         self.serial_port.write((command + '\r').encode())
    #         self.command_sent.emit(f"Sending command: {command}")
    #         response = self.serial_port.readline().decode().strip()
    #         self.response_received.emit(f"Received response: {response}")
    #         return response
    #     except serial.SerialException as e:
    #         self.error_occurred.emit(f"Error sending command: {e}")
    #         return ""

    # def check_motion(self):
    #     iteration_count = 0
    #     max_iterations = 100  # Limit the number of iterations for debugging
    #     while iteration_count < max_iterations:
    #         if self.abort_flag:
    #             self.send_command('2 t 0')
    #             self.motion_checked.emit("Move aborted.")
    #             break
    #         res = self.send_command('2 g r0xa0')
    #         val = res[2:]
    #         # Check 28th bit
    #         if val.isnumeric():
    #             if ((int(val)) & (1 << 27) == 0):
    #                 self.motion_checked.emit("Not moving or move done!\n")
    #                 break
    #             else:
    #                 self.motion_checked.emit("In motion\r")
    #                 self.send_command('2 g r0x32')
    #         else:
    #             self.motion_checked.emit(f"Error: {res}. Couldn't check motion")
    #             break
    #         iteration_count += 1
    #         self.motion_checked.emit(f"Iteration: {iteration_count}")

    #     if iteration_count >= max_iterations:
    #         self.motion_checked.emit("Reached maximum iterations, exiting loop")

    # @Slot()
    # def abort_move(self):
    #     self.abort_flag = True
    #     self.send_command('2 t 0')
        
