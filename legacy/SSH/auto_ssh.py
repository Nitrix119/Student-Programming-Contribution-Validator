import inspect
import os

import paramiko
import shlex
import logging
from pathlib import Path
from functools import wraps

from key_manager import KeyManager


class AutoSSH:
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

    def set_org(self, org):
        self._org = org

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
    def get_files_from_dir(self, dir_path = "/home/ec2-user/output_temp/", destination_path=None, sftp=None, keep_alive=False):
        if not destination_path:
            destination_path = self.output_path
        if not os.path.exists(destination_path):
            os.mkdir(destination_path)

        file_list = sftp.listdir_attr(dir_path)
        for file_obj in file_list:
            remote_path = dir_path + file_obj.filename
            local_path = destination_path + file_obj.filename


            self.logger.info(f"Downloading file: {remote_path}")
            sftp.get(remote_path, local_path)
        self.logger.info(f"File downloading complete. All files saved to: {destination_path}")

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
    def run_judgement_once(self, journal_path, since, until, keep_alive=False):
        script = "python3 HonorsResearchProject/judgement.py"
        args = [
            f"input_temp/{journal_path.name}",
            since,
            until,
            self._org,
            f"output_temp/"
        ]
        self.run_command_with_bash_interactive(script, args)

        self.logger.info("Judgement finished. Pulling results log...")
        # Get results
        self.get_files_from_dir(destination_path=self.output_path, keep_alive=True)

        self.logger.info("Cleaning up...")
        # Clean input files used
        self.purge_temp_folder("input", keep_alive=True)

        # Clean output files used
        self.purge_temp_folder("output", keep_alive=True)

    @with_managed_ssh
    def run_judgement_once(self, repo_json_path, since, until, keep_alive=False):
        script = "python3 HonorsResearchProject/judgement_v2.py"
        args = [
            f"input_temp/{repo_json_path.name}",
            since,
            until,
            self._org,
            f"output_temp/"
        ]
        self.run_command_with_bash_interactive(script, args)

        self.logger.info("Judgement finished. Pulling results log...")
        # Get results
        self.get_files_from_dir(destination_path=self.output_path, keep_alive=True)

        self.logger.info("Cleaning up...")
        # Clean input files used
        self.purge_temp_folder("input", keep_alive=True)

        # Clean output files used
        self.purge_temp_folder("output", keep_alive=True)

    def run_command_with_bash_interactive(self, cmd, args):
        # Convert all to strings and safely quote
        quoted_args = " ".join(shlex.quote(str(arg)) for arg in args)

        # Build full command
        full_command = f"{cmd} {quoted_args}"

        # Wrap in bash -ic
        bash_command = f'bash -ic {shlex.quote(full_command)}'

        self.logger.info(f"Running bash command: {bash_command}")

        stdin, stdout, stderr = self.ssh.exec_command(bash_command)
        # for line in iter(stdout.readline, ""):
        #     print(line, end='')

        # Make sure we get error messages for testing
        for line in iter(stderr.readline, ""):
            print(line, end='')

    @with_managed_ssh
    def wake_ollama(self, keep_alive = False):
        cmd = "python3 wake_ollama.py"
        self.run_command_with_bash_interactive(cmd, [])

    @with_managed_ssh
    def wake_tika(self, keep_alive = False):
        # TODO: Implement this, add a permanent small PDF on the server to use for waking up Apache Tika
        pass

    def notify_observers(self, message, progress, data):
        if self.observers is not None:
            for observer in self.observers:
                observer.notify(message, progress, data)


if __name__ == '__main__':
    path = r"E:\HonorsResearchProject\processing\capstone-project-2024-s1-team-3-ghost-code_data.json"

    uplink = AutoSSH()
    #uplink.send_files([path])
    uplink.get_files_from_dir(dir_path="input_temp/")