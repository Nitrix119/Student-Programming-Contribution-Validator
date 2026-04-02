import inspect
import os
import time

import paramiko
import shlex
import logging
from pathlib import Path
from functools import wraps

from key_manager import KeyManager


class AutoSSHv2:
    # EC2 credentials
    hostname = KeyManager.get_token('EC2_HOSTNAME')
    username = KeyManager.get_token('EC2_USERNAME')
    key_path = KeyManager.get_token('EC2_KEY_PATH')
    key = paramiko.RSAKey.from_private_key_file(key_path)

    def __init__(self, logger=logging.getLogger(), output_path='output_temp/', observers=None):
        self.ssh = paramiko.SSHClient()
        self.ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())

        self.ssh_connected = False
        self.logger = logger

        self.output_path = output_path
        self.observers = observers if observers is not None else []

        self._org = None

    def register_observer(self, observer):
        self.observers.append(observer)

    def ask_connect_ssh(self):
        if not self.ssh_connected:
            self.ssh.connect(self.hostname, username=self.username, pkey=self.key)
            self.ssh_connected = True

    def ask_close_ssh(self):
        if self.ssh_connected:
            self.ssh.close()
            self.ssh_connected = False

    @staticmethod
    def with_managed_ssh(method):
        @wraps(method)
        def wrapper(self, *args, **kwargs):
            keep_alive = kwargs.get("keep_alive", False)
            self.ask_connect_ssh()
            sftp = self.ssh.open_sftp()

            try:
                # Inspect the function signature to see if 'sftp' is expected
                sig = inspect.signature(method)
                if 'sftp' in sig.parameters:
                    return method(self, *args, sftp=sftp, **kwargs)
                else:
                    return method(self, *args, **kwargs)

            except Exception as e:
                self.logger.error(f"Error at auto_ssh.py -> with_managed_ssh() -> {method.__name__}")
                self.logger.error(e)
            finally:
                sftp.close()
                if not keep_alive:
                    self.ask_close_ssh()

        return wrapper

    @with_managed_ssh
    def send_files(self, file_paths: list, destination_path="/home/ec2-user/input_temp/", sftp=None, keep_alive=False):
        for file in file_paths:
            file_path = Path(file)
            self.logger.info("Uploading file: {}".format(file_path))
            sftp.put(file, destination_path + file_path.name)
        self.logger.info("File uploading complete.")

    @with_managed_ssh
    def get_file_from_remote(self, remote_file_path, destination_dir=None, sftp=None, keep_alive=False):
        if not destination_dir:
            destination_dir = self.output_path
        if not os.path.exists(destination_dir):
            os.mkdir(destination_dir)

        file_name = Path(remote_file_path).name
        local_destination_path = destination_dir / file_name

        self.logger.info(f"Downloading file: {remote_file_path}")
        sftp.get(remote_file_path, local_destination_path)
        self.logger.info(f"File download complete. Saved to: {local_destination_path}")

    @with_managed_ssh
    def purge_temp_folder(self, temp_folder_to_purge, keep_alive=False):
        if temp_folder_to_purge in ["input", "output"]:
            stdin, stdout, stderr = self.ssh.exec_command(f'rm -rf /home/ec2-user/{temp_folder_to_purge}_temp/*')

            # Make sure we get error messages for testing
            for line in iter(stderr.readline, ""):
                print(line, end='')

        else:
            raise ValueError(f"Temp folder '{temp_folder_to_purge}' does not exist.")

    @with_managed_ssh
    def send_and_set_roster_file(self, roster_type, roster_file_path, keep_alive=False):
        self.notify_observers(f"Allocating {roster_type} roster...", 0, None)
        roster_file_path = Path(roster_file_path)

        self.logger.info(f"Sending {roster_type} roster file: {roster_file_path}")
        self.send_files([roster_file_path], keep_alive=True)
        self.logger.info("File sent. Assigning to env...")

        script = "python3 HonorsResearchProject/set_roster_file.py"
        args = [
            roster_type,
            f"input_temp/{roster_file_path.name}"
        ]
        self.run_command_with_bash_interactive(script, args)

        self.logger.info("Roster assignment complete. Cleaning up...")
        # Clean input files used
        self.purge_temp_folder("input", keep_alive=True)

    @with_managed_ssh
    def run_judgement_script(self, remote_input_file_name, remote_output_file_name, num_self_refine_iterations=0):
        remote_input_file_name = Path(remote_input_file_name)
        remote_output_file_name = Path(remote_output_file_name)

        script = "python3 -u HonorsResearchProject/call_judgement_json.py"
        args = [
            f"input_temp/{remote_input_file_name.name}",
            f"output_temp/{remote_output_file_name.name}",
            num_self_refine_iterations
        ]
        self.run_command_with_bash_interactive(script, args)

    def log_exec_command_responses(self, channel, stderr):
        stdout_buffer = ""
        stderr_buffer = ""

        while not channel.exit_status_ready() or channel.recv_ready() or channel.recv_stderr_ready():
            # Handle stdout
            if channel.recv_ready():
                chunk = channel.recv(1024).decode('utf-8')
                stdout_buffer += chunk

                while '\n' in stdout_buffer:
                    line, stdout_buffer = stdout_buffer.split('\n', 1)
                    line = line.strip()
                    if line.startswith("##OBSERVER##"):
                        pass  # or dispatch to GUI
                    else:
                        self.logger.info(line)

            # Handle stderr
            if channel.recv_stderr_ready():
                err_chunk = channel.recv_stderr(1024).decode('utf-8')
                stderr_buffer += err_chunk

                while '\n' in stderr_buffer:
                    err_line, stderr_buffer = stderr_buffer.split('\n', 1)
                    err_line = err_line.strip()
                    self.logger.error(err_line)

            time.sleep(0.1)

        # Flush remaining stdout
        if stdout_buffer:
            line = stdout_buffer.strip()
            if line.startswith("##OBSERVER##"):
                pass
            else:
                self.logger.info(line)

        # Flush remaining stderr
        if stderr_buffer:
            self.logger.error(stderr_buffer.strip())

    def run_command_with_bash_interactive(self, cmd, args):
        # Convert all to strings and safely quote
        quoted_args = " ".join(shlex.quote(str(arg)) for arg in args)

        # Build full command
        full_command = f"{cmd} {quoted_args}"

        # Wrap in bash -ic
        bash_command = f'bash -ic {shlex.quote(full_command)}'

        self.logger.info(f"Running bash command: {bash_command}")

        stdin, stdout, stderr = self.ssh.exec_command(bash_command, get_pty=True)
        channel = stdout.channel
        channel.settimeout(0.0)
        self.log_exec_command_responses(channel, stderr)

        # Make sure we get error messages for testing
        for line in iter(stderr.readline, ""):
            print(line, end='')

    def notify_observers(self, message, progress, data):
        if self.observers is not None:
            for observer in self.observers:
                observer.notify(message, progress, data)


if __name__ == '__main__':
    path = r"E:\HonorsResearchProject\processing\capstone-project-2024-s1-team-3-ghost-code_data.json"

    uplink = AutoSSHv2()