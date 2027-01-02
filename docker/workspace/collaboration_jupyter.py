"""Root-owned configuration used only for approved edit-only document accounts."""

import os

from jobs.common.workspaces.ingress import install

install("collaboration")

c = get_config()  # type: ignore[name-defined]  # noqa: F821
generation = "/home/workspace/generations/" + str(int(os.environ["RP_COLLABORATION_EPOCH"]))
c.ServerApp.ip = "0.0.0.0"
c.ServerApp.port = 8888
c.ServerApp.open_browser = False
c.ServerApp.root_dir = generation + "/source"
c.ServerApp.allow_remote_access = True
c.ServerApp.identity_provider_class = (
    "jobs.common.collaboration.server.CollaborationIdentityProvider"
)
c.ServerApp.authorizer_class = "jobs.common.collaboration.server.CollaborationAuthorizer"
c.ServerApp.contents_manager_class = "jobs.common.collaboration.server.SingleNotebookContents"
c.ServerApp.terminals_enabled = False
c.ServerApp.disable_check_xsrf = False
c.ServerApp.max_body_size = 4_100_000
c.ServerApp.websocket_max_message_size = 4_100_000
c.ServerApp.tornado_settings = {
    "page_config_data": {"disableRTC": False, "serverSideExecution": False}
}
c.HubOAuth.cache_max_age = 0
c.ServerApp.jpserver_extensions = {
    "jupyter_server_ydoc": False,
    "jupyter_server_proxy": False,
    "jupyter_lsp": False,
    "jupyter_server_terminals": False,
    "jobs.common.collaboration.server": True,
}
c.CollaborationExtension.disable_rtc = False
c.CollaborationExtension.server_side_execution = False
c.CollaborationExtension.file_poll_interval = 0
c.CollaborationExtension.document_save_delay = 0.2
c.CollaborationExtension.document_cleanup_delay = None
c.CollaborationExtension.session_store_path = generation + "/state/sessions.json"
c.BaseFileIdManager.db_path = generation + "/state/fileids.db"
c.SQLiteYStore.db_path = generation + "/state/updates.db"
c.LabApp.user_settings_dir = "/tmp/lab-settings"
c.LabApp.workspaces_dir = "/tmp/lab-workspaces"
c.LabApp.app_settings_dir = "/etc/jarvis/collaboration-settings"
