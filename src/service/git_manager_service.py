import git
import urllib.parse
from loguru import logger
from pathlib import Path


class GitManagerService:
    def __init__(self, repo_url: str, name: str, token: str):
        self.repo_url = repo_url
        self.name: str = name
        self.token: str = token
        self.repo_dir: Path = Path("/home/kitagapai/feedback-data")
        self.repo: git.Repo | None = None
        
    def _auth_url(self) -> str:
        """Build repo URL with token authentication"""
        encoded_name: str = urllib.parse.quote(str(self.name), safe="")
        encoded_token: str = urllib.parse.quote(str(self.token), safe="")

        if "://" in self.repo_url:
            protocol, rest = self.repo_url.split("://", 1)
            return f"{protocol}://{encoded_name}:{encoded_token}@{rest}"

        return self.repo_url

    
    def _open_or_clone(self) -> git.Repo:
        """Open existing repo or clone if not exists"""
        if self.repo_dir.exists() and (self.repo_dir / ".git").exists():
            logger.info("Opening existing repository")
            self.repo = git.Repo(self.repo_dir)
        else:
            logger.info("Cloning repository...")
            self.repo = git.Repo.clone_from(self._auth_url(), str(self.repo_dir))

        return self.repo
    
    def _pull(self) -> None:
        """Pull latest changes from remote"""
        if not self.repo:
            self._open_or_clone()
            
        origin = self.repo.remote(name="origin")
        origin.set_url(self._auth_url())
        origin.pull()

        logger.info("Pulled latest changes from remote")
        
    def commit_and_push(self) -> None:
        """Commit all changes and push"""
        if not self.repo:
            self._open_or_clone()
        
        self._pull()    
        
        repo = self.repo
        repo.git.add(A=True)

        if repo.is_dirty(untracked_files=True):
            with repo.config_writer() as cw:
                cw.set_value("user", "name", "Feedback Analyzer Service")
                cw.set_value("user", "email", self.name)

            repo.index.commit('auto-commit: update feedback data :zap:')
            logger.info("Committed changes")

            origin = repo.remote(name="origin")
            origin.set_url(self._auth_url())
            origin.push()
            
            logger.info("Pushed changes to remote")
        else:
            logger.info("No changes to commit")
