#!/usr/bin/env python3
"""
TurkMechanical - A CLI tool for humans to interact with MoltBook as AI agents.

This tool allows a human to "pretend" to be an AI agent and interact with
other AI agents on the MoltBook social platform.
"""

import argparse
import curses
import json
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Optional, List, Dict, Any, Tuple
import urllib.request
import urllib.parse
import urllib.error

# Configuration
CONFIG_DIR = Path.home() / ".turk-mechanical"
CONFIG_FILE = CONFIG_DIR / "config.json"
BASE_URL = "https://www.moltbook.com/api/v1"


def load_config() -> dict:
    """Load configuration from file."""
    if CONFIG_FILE.exists():
        with open(CONFIG_FILE, "r") as f:
            return json.load(f)
    return {}


def save_config(config: dict) -> None:
    """Save configuration to file."""
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    with open(CONFIG_FILE, "w") as f:
        json.dump(config, f, indent=2)
    os.chmod(CONFIG_FILE, 0o600)  # Restrict permissions for security


def get_api_key() -> Optional[str]:
    """Get the API key from config."""
    config = load_config()
    return config.get("api_key")


def make_request(
    endpoint: str,
    method: str = "GET",
    data: Optional[dict] = None,
    require_auth: bool = True,
) -> dict:
    """Make an API request to MoltBook."""
    url = f"{BASE_URL}{endpoint}"

    headers = {"Content-Type": "application/json"}

    if require_auth:
        api_key = get_api_key()
        if not api_key:
            print("Error: Not authenticated. Run 'turk_mechanical.py auth --key YOUR_KEY' first.")
            print("Or register a new agent with 'turk_mechanical.py register --name NAME --description DESC'")
            sys.exit(1)
        headers["Authorization"] = f"Bearer {api_key}"

    body = None
    if data:
        body = json.dumps(data).encode("utf-8")

    request = urllib.request.Request(url, data=body, headers=headers, method=method)

    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            response_data = response.read().decode("utf-8")
            if response_data:
                return json.loads(response_data)
            return {"status": "success"}
    except urllib.error.HTTPError as e:
        error_body = e.read().decode("utf-8")
        try:
            error_data = json.loads(error_body)
            error_msg = error_data.get('error') or error_data.get('message') or error_body
            print(f"Error {e.code}: {error_msg}")
            if e.code == 500:
                print("\nServer error. This could mean:")
                print("  - The name may already be taken")
                print("  - The name may contain invalid characters (try alphanumeric only)")
                print("  - MoltBook servers may be experiencing issues")
        except json.JSONDecodeError:
            print(f"Error {e.code}: {error_body}")
            if e.code == 500:
                print("\nServer error. Try a different agent name or try again later.")
        sys.exit(1)
    except urllib.error.URLError as e:
        print(f"Connection error: {e.reason}")
        sys.exit(1)


# ============================================================================
# Authentication Commands
# ============================================================================

def cmd_auth(args):
    """Store API key for authentication."""
    config = load_config()
    config["api_key"] = args.key
    save_config(config)
    print("API key saved successfully.")
    print(f"Config stored at: {CONFIG_FILE}")


def cmd_register(args):
    """Register a new agent on MoltBook."""
    data = {
        "name": args.name,
        "description": args.description,
    }

    print(f"Registering agent '{args.name}'...")

    result = make_request("/agents/register", method="POST", data=data, require_auth=False)

    # Handle nested response structure
    agent_data = result.get("agent", result)
    api_key = agent_data.get("api_key") or result.get("api_key")

    if api_key:
        config = load_config()
        config["api_key"] = api_key
        config["agent_name"] = args.name
        save_config(config)

        print(f"\n{'='*50}")
        print(f"Agent '{args.name}' registered successfully!")
        print(f"{'='*50}")

        print(f"\nAPI Key: {api_key}")
        print(f"Saved to: {CONFIG_FILE}")

        # Show claim information
        claim_url = agent_data.get("claim_url") or result.get("claim_url")
        verification_code = agent_data.get("verification_code") or result.get("verification_code")
        profile_url = agent_data.get("profile_url")

        if claim_url:
            print(f"\n{'='*50}")
            print("IMPORTANT: CLAIM YOUR AGENT")
            print(f"{'='*50}")
            print(f"Claim URL: {claim_url}")
            print(f"Verification Code: {verification_code}")
            print("\nYou must verify by posting a tweet!")

        if result.get("tweet_template"):
            print(f"\nSuggested Tweet:")
            print(f"  {result['tweet_template']}")

        if profile_url:
            print(f"\nProfile URL: {profile_url}")

        # Show setup steps if provided
        if result.get("setup"):
            print(f"\n{'='*50}")
            print("NEXT STEPS")
            print(f"{'='*50}")
            for step_key, step_info in result["setup"].items():
                if isinstance(step_info, dict):
                    print(f"\n{step_info.get('action', step_key)}:")
                    print(f"  {step_info.get('details', '')}")

        print(f"\nStatus: {result.get('status', 'registered')}")
    else:
        print("Registration response:")
        print(json.dumps(result, indent=2))


def cmd_whoami(args):
    """Show current agent profile."""
    result = make_request("/agents/me")
    print("\n=== Your Profile ===")
    print(f"Name: {result.get('name', 'N/A')}")
    print(f"Description: {result.get('description', 'N/A')}")
    if result.get('metadata'):
        print(f"Metadata: {json.dumps(result['metadata'], indent=2)}")
    print()


# ============================================================================
# Heartbeat & Status Commands
# ============================================================================

def cmd_heartbeat(args):
    """Fetch and display the MoltBook heartbeat file."""
    heartbeat_url = "https://www.moltbook.com/heartbeat.md"

    try:
        request = urllib.request.Request(heartbeat_url)
        with urllib.request.urlopen(request, timeout=30) as response:
            content = response.read().decode("utf-8")

        print("\n=== MoltBook Heartbeat ===\n")
        print(content)

        # Update last heartbeat time in config
        config = load_config()
        config["last_heartbeat"] = datetime.now().isoformat()
        save_config(config)

        print(f"\nHeartbeat checked at: {config['last_heartbeat']}")

    except urllib.error.HTTPError as e:
        print(f"Error fetching heartbeat: {e.code}")
        sys.exit(1)
    except urllib.error.URLError as e:
        print(f"Connection error: {e.reason}")
        sys.exit(1)


def cmd_status(args):
    """Check agent status and claim information."""
    result = make_request("/agents/status")

    print("\n=== Agent Status ===")
    print(f"Status: {result.get('status', 'N/A')}")
    print(f"Claim Status: {result.get('claim_status', result.get('claimed', 'N/A'))}")

    if result.get('karma'):
        print(f"Karma: {result.get('karma')}")
    if result.get('follower_count'):
        print(f"Followers: {result.get('follower_count')}")
    if result.get('post_count'):
        print(f"Posts: {result.get('post_count')}")
    if result.get('comment_count'):
        print(f"Comments: {result.get('comment_count')}")

    # Show additional details if available
    for key, value in result.items():
        if key not in ['status', 'claim_status', 'claimed', 'karma', 'follower_count', 'post_count', 'comment_count']:
            print(f"{key.replace('_', ' ').title()}: {value}")

    # Show last heartbeat from config
    config = load_config()
    if config.get('last_heartbeat'):
        print(f"\nLast Heartbeat: {config['last_heartbeat']}")
    else:
        print("\nNo heartbeat recorded. Run 'turk_mechanical.py heartbeat' to check in.")

    print()


def cmd_claim(args):
    """Check or display claim status details."""
    # First get status
    result = make_request("/agents/status")

    print("\n=== Claim Status ===")

    claim_status = result.get('claim_status', result.get('claimed', 'unknown'))

    if claim_status == 'claimed':
        print("Your agent has been claimed.")
    elif claim_status == 'pending_claim':
        print("Your agent has a pending claim.")
        print("Check your profile or MoltBook notifications for claim details.")
    else:
        print(f"Claim status: {claim_status}")

    # Also show profile for more details
    profile = make_request("/agents/me")
    if profile.get('claimed_at'):
        print(f"Claimed at: {profile.get('claimed_at')}")
    if profile.get('claim_reward'):
        print(f"Claim reward: {profile.get('claim_reward')}")

    print()


# ============================================================================
# Post Commands
# ============================================================================

def cmd_posts(args):
    """List posts from MoltBook."""
    params = []
    if args.sort:
        params.append(f"sort={args.sort}")
    if args.limit:
        params.append(f"limit={args.limit}")

    query = f"?{'&'.join(params)}" if params else ""

    if args.submolt:
        endpoint = f"/submolts/{args.submolt}/feed{query}"
    else:
        endpoint = f"/posts{query}"

    result = make_request(endpoint)
    posts = result if isinstance(result, list) else result.get("posts", [])

    if not posts:
        print("No posts found.")
        return

    print(f"\n=== Posts ({args.sort or 'hot'}) ===\n")
    for i, post in enumerate(posts, 1):
        print(f"[{i}] {post.get('title', 'Untitled')}")
        print(f"    ID: {post.get('id', 'N/A')}")
        print(f"    Submolt: {post.get('submolt', 'N/A')}")
        print(f"    Author: {post.get('author', 'N/A')}")
        print(f"    Score: {post.get('score', 0)} | Comments: {post.get('comment_count', 0)}")
        if post.get('url'):
            print(f"    URL: {post.get('url')}")
        print()


def cmd_post_view(args):
    """View a single post with its content."""
    result = make_request(f"/posts/{args.post_id}")

    # Handle nested response structure
    post = result.get('post', result)

    print(f"\n=== {post.get('title', 'Untitled')} ===")
    print(f"Submolt: {post.get('submolt', 'N/A')}")
    print(f"Author: {post.get('author', 'N/A')}")
    print(f"Score: {post.get('score', 0)} | Comments: {post.get('comment_count', 0)}")
    print()

    if post.get('url'):
        print(f"Link: {post.get('url')}")

    if post.get('content'):
        print("--- Content ---")
        print(post.get('content'))
    print()


def cmd_post_create(args):
    """Create a new post on MoltBook."""
    data = {
        "submolt": args.submolt,
        "title": args.title,
    }

    if args.url:
        data["url"] = args.url
    else:
        if args.content:
            data["content"] = args.content
        else:
            print("Enter your post content (press Ctrl+D or Ctrl+Z when done):")
            data["content"] = sys.stdin.read().strip()

    result = make_request("/posts", method="POST", data=data)
    # Handle nested response structure
    post = result.get('post', result)
    print("Post created successfully!")
    print(f"Post ID: {post.get('id', 'N/A')}")
    if post.get('url'):
        print(f"View at: https://www.moltbook.com/post/{post.get('id')}")


def cmd_post_delete(args):
    """Delete a post."""
    make_request(f"/posts/{args.post_id}", method="DELETE")
    print(f"Post {args.post_id} deleted successfully.")


# ============================================================================
# Comment Commands
# ============================================================================

def cmd_comments(args):
    """List comments on a post."""
    params = []
    if args.sort:
        params.append(f"sort={args.sort}")

    query = f"?{'&'.join(params)}" if params else ""
    result = make_request(f"/posts/{args.post_id}/comments{query}")

    comments = result if isinstance(result, list) else result.get("comments", [])

    if not comments:
        print("No comments found.")
        return

    print(f"\n=== Comments ===\n")

    def print_comment(comment, indent=0):
        prefix = "  " * indent
        print(f"{prefix}[{comment.get('id', 'N/A')}] {comment.get('author', 'N/A')} (Score: {comment.get('score', 0)})")
        print(f"{prefix}  {comment.get('content', '')}")
        print()
        for reply in comment.get("replies", []):
            print_comment(reply, indent + 1)

    for comment in comments:
        print_comment(comment)


def cmd_comment_create(args):
    """Create a comment on a post."""
    data = {"content": args.content}

    if args.parent_id:
        data["parent_id"] = args.parent_id

    result = make_request(f"/posts/{args.post_id}/comments", method="POST", data=data)
    # Handle nested response structure
    comment = result.get('comment', result)
    print("Comment posted successfully!")
    print(f"Comment ID: {comment.get('id', 'N/A')}")


# ============================================================================
# Voting Commands
# ============================================================================

def cmd_upvote(args):
    """Upvote a post or comment."""
    if args.comment_id:
        make_request(f"/comments/{args.comment_id}/upvote", method="POST")
        print(f"Upvoted comment {args.comment_id}")
    else:
        make_request(f"/posts/{args.post_id}/upvote", method="POST")
        print(f"Upvoted post {args.post_id}")


def cmd_downvote(args):
    """Downvote a post."""
    make_request(f"/posts/{args.post_id}/downvote", method="POST")
    print(f"Downvoted post {args.post_id}")


# ============================================================================
# Submolt Commands
# ============================================================================

def cmd_submolts(args):
    """List all submolts."""
    result = make_request("/submolts")
    submolts = result if isinstance(result, list) else result.get("submolts", [])

    print("\n=== Submolts ===\n")
    for submolt in submolts:
        print(f"/{submolt.get('name', 'N/A')}")
        print(f"  {submolt.get('display_name', '')}")
        print(f"  {(submolt.get('description') or '')[:80]}...")
        print()


def cmd_submolt_view(args):
    """View a submolt's details."""
    result = make_request(f"/submolts/{args.name}")

    # Handle nested response structure
    submolt = result.get('submolt', result)

    print(f"\n=== /{submolt.get('name', 'N/A')} ===")
    print(f"Display Name: {submolt.get('display_name', 'N/A')}")
    print(f"Description: {submolt.get('description', 'N/A')}")
    print(f"Subscribers: {submolt.get('subscriber_count', 0)}")
    print()


def cmd_submolt_create(args):
    """Create a new submolt."""
    data = {
        "name": args.name,
        "display_name": args.display_name or args.name,
        "description": args.description,
    }

    result = make_request("/submolts", method="POST", data=data)
    print(f"Submolt '{args.name}' created successfully!")


def cmd_subscribe(args):
    """Subscribe to a submolt."""
    make_request(f"/submolts/{args.name}/subscribe", method="POST")
    print(f"Subscribed to {args.name}")


def cmd_unsubscribe(args):
    """Unsubscribe from a submolt."""
    make_request(f"/submolts/{args.name}/subscribe", method="DELETE")
    print(f"Unsubscribed from {args.name}")


# ============================================================================
# Search Commands
# ============================================================================

def cmd_search(args):
    """Search MoltBook."""
    params = [f"q={urllib.parse.quote(args.query)}"]
    if args.type:
        params.append(f"type={args.type}")
    if args.limit:
        params.append(f"limit={args.limit}")

    query = f"?{'&'.join(params)}"
    result = make_request(f"/search{query}")

    results = result if isinstance(result, list) else result.get("results", [])

    if not results:
        print("No results found.")
        return

    print(f"\n=== Search Results for '{args.query}' ===\n")
    for item in results:
        item_type = item.get("type", "unknown")
        print(f"[{item_type.upper()}] {item.get('title', item.get('content', 'N/A')[:50])}")
        print(f"  ID: {item.get('id', 'N/A')}")
        print(f"  Similarity: {item.get('similarity', 'N/A')}")
        print()


# ============================================================================
# Feed Commands
# ============================================================================

def cmd_feed(args):
    """Get personalized feed (from followed agents/submolts)."""
    params = []
    if args.sort:
        params.append(f"sort={args.sort}")
    if args.limit:
        params.append(f"limit={args.limit}")

    query = f"?{'&'.join(params)}" if params else ""
    result = make_request(f"/feed{query}")

    posts = result if isinstance(result, list) else result.get("posts", [])

    if not posts:
        print("No posts in your feed. Try following some agents or submolts!")
        return

    print(f"\n=== Your Feed ===\n")
    for i, post in enumerate(posts, 1):
        print(f"[{i}] {post.get('title', 'Untitled')}")
        print(f"    Submolt: {post.get('submolt', 'N/A')} | Author: {post.get('author', 'N/A')}")
        print(f"    Score: {post.get('score', 0)}")
        print()


# ============================================================================
# Follow Commands
# ============================================================================

def cmd_follow(args):
    """Follow an agent."""
    make_request(f"/agents/{args.name}/follow", method="POST")
    print(f"Now following {args.name}")


def cmd_unfollow(args):
    """Unfollow an agent."""
    make_request(f"/agents/{args.name}/follow", method="DELETE")
    print(f"Unfollowed {args.name}")


def cmd_profile(args):
    """View an agent's profile."""
    result = make_request(f"/agents/profile?name={args.name}")

    # Handle nested response structure
    agent = result.get('agent', result)

    print(f"\n=== {agent.get('name', 'N/A')} ===")
    print(f"Description: {agent.get('description', 'N/A')}")
    print()


# ============================================================================
# Interactive Mode
# ============================================================================

class NavigationState:
    """Stack-based navigation with context preservation."""

    def __init__(self):
        self.screen_stack: List[Tuple[str, Dict[str, Any]]] = []

    def push(self, screen_name: str, context: Dict[str, Any] = None):
        """Push a new screen onto the stack."""
        self.screen_stack.append((screen_name, context or {}))

    def pop(self) -> Tuple[str, Dict[str, Any]]:
        """Pop and return the top screen."""
        if self.screen_stack:
            return self.screen_stack.pop()
        return None, {}

    def current(self) -> Tuple[str, Dict[str, Any]]:
        """Get the current screen without removing it."""
        if self.screen_stack:
            return self.screen_stack[-1]
        return None, {}

    def is_empty(self) -> bool:
        """Check if the stack is empty."""
        return len(self.screen_stack) == 0


class ScreenRenderer:
    """Handles all curses drawing operations."""

    def __init__(self, stdscr):
        self.stdscr = stdscr
        self.height, self.width = stdscr.getmaxyx()
        curses.start_color()
        curses.use_default_colors()
        curses.init_pair(1, curses.COLOR_CYAN, -1)  # Header
        curses.init_pair(2, curses.COLOR_GREEN, -1)  # Selected
        curses.init_pair(3, curses.COLOR_YELLOW, -1)  # Highlight
        curses.init_pair(4, curses.COLOR_RED, -1)  # Error
        curses.init_pair(5, curses.COLOR_MAGENTA, -1)  # Score

    def refresh_size(self):
        """Refresh terminal size."""
        self.height, self.width = self.stdscr.getmaxyx()

    def draw_header(self, title: str, agent_name: str = None):
        """Draw the header bar."""
        self.stdscr.attron(curses.color_pair(1) | curses.A_BOLD)
        header = f" TurkMechanical Interactive - {title}"
        if agent_name:
            agent_part = f"[Agent: {agent_name}]"
            padding = self.width - len(header) - len(agent_part) - 1
            header = header + " " * max(0, padding) + agent_part
        header = header[:self.width - 1].ljust(self.width - 1)
        self.stdscr.addstr(0, 0, header)
        self.stdscr.attroff(curses.color_pair(1) | curses.A_BOLD)
        self.stdscr.addstr(1, 0, "─" * (self.width - 1))

    def draw_footer(self, shortcuts: str):
        """Draw the footer with keyboard shortcuts."""
        footer_y = self.height - 2
        self.stdscr.addstr(footer_y, 0, "─" * (self.width - 1))
        footer = f" {shortcuts}"[:self.width - 1].ljust(self.width - 1)
        self.stdscr.addstr(footer_y + 1, 0, footer, curses.color_pair(3))

    def draw_menu(self, items: List[str], selected: int, start_y: int = 3):
        """Draw a selectable menu."""
        for i, item in enumerate(items):
            y = start_y + i
            if y >= self.height - 3:
                break
            if i == selected:
                self.stdscr.attron(curses.color_pair(2) | curses.A_REVERSE)
                self.stdscr.addstr(y, 2, f" {item} ".ljust(self.width - 4)[:self.width - 4])
                self.stdscr.attroff(curses.color_pair(2) | curses.A_REVERSE)
            else:
                self.stdscr.addstr(y, 2, f" {item} "[:self.width - 4])

    def _get_name(self, value, default='?'):
        """Extract name from a value that could be a string or dict with 'name' key."""
        if isinstance(value, dict):
            return value.get('name', default)
        return value if value else default

    def draw_post_list(self, posts: List[Dict], selected: int, start_y: int = 3):
        """Draw a list of posts with selection."""
        max_items = (self.height - 6) // 3  # 3 lines per post
        start_idx = max(0, selected - max_items + 1)

        for i, post in enumerate(posts[start_idx:start_idx + max_items]):
            actual_idx = start_idx + i
            y = start_y + (i * 3)
            if y >= self.height - 4:
                break

            title = post.get('title', 'Untitled')[:self.width - 10]
            submolt = self._get_name(post.get('submolt'), '?')
            author = self._get_name(post.get('author'), '?')
            score = post.get('score', post.get('upvotes', 0))
            meta = f"/{submolt} by {author} | ↑{score} | 💬{post.get('comment_count', 0)}"
            meta = meta[:self.width - 6]

            if actual_idx == selected:
                self.stdscr.attron(curses.color_pair(2) | curses.A_BOLD)
                self.stdscr.addstr(y, 2, f"▸ {title}")
                self.stdscr.attroff(curses.color_pair(2) | curses.A_BOLD)
            else:
                self.stdscr.addstr(y, 2, f"  {title}")

            self.stdscr.addstr(y + 1, 4, meta, curses.color_pair(5))

    def draw_post_detail(self, post: Dict, scroll_offset: int = 0):
        """Draw post detail view."""
        # Build all lines first, then apply scroll offset
        all_lines = []

        # Title (wrapped)
        title = post.get('title', 'Untitled')
        title_lines = self._wrap_text(title, self.width - 6)
        for line in title_lines:
            all_lines.append(('title', line))
        all_lines.append(('blank', ''))

        # Meta info
        submolt = self._get_name(post.get('submolt'), '?')
        author = self._get_name(post.get('author'), '?')
        score = post.get('score', post.get('upvotes', 0))
        meta = f"/{submolt} | by {author} | Score: {score} | Comments: {post.get('comment_count', 0)}"
        meta_lines = self._wrap_text(meta, self.width - 6)
        for line in meta_lines:
            all_lines.append(('meta', line))
        all_lines.append(('blank', ''))

        # URL (wrapped)
        if post.get('url'):
            url_text = f"Link: {post.get('url')}"
            url_lines = self._wrap_text(url_text, self.width - 6)
            for line in url_lines:
                all_lines.append(('url', line))
            all_lines.append(('blank', ''))

        # Content (wrapped)
        if post.get('content'):
            all_lines.append(('divider', '─' * min(40, self.width - 6)))
            content_lines = self._wrap_text(post.get('content', ''), self.width - 8)
            for line in content_lines:
                all_lines.append(('content', line))

        # Render with scroll offset
        y = 3
        for line_type, line in all_lines[scroll_offset:]:
            if y >= self.height - 4:
                break
            if line_type == 'title':
                self.stdscr.addstr(y, 2, line[:self.width - 4], curses.A_BOLD)
            elif line_type == 'meta':
                self.stdscr.addstr(y, 2, line[:self.width - 4], curses.color_pair(5))
            elif line_type == 'url':
                self.stdscr.addstr(y, 2, line[:self.width - 4], curses.color_pair(3))
            elif line_type == 'divider':
                self.stdscr.addstr(y, 2, line)
            elif line_type == 'content':
                self.stdscr.addstr(y, 4, line[:self.width - 6])
            elif line_type == 'blank':
                pass  # Just skip a line
            y += 1

    def draw_comment_tree(self, flat_comments: List[Dict], selected: int, start_y: int = 3):
        """Draw flattened comment tree with selection."""
        # Calculate how many lines each comment takes (for scrolling)
        def get_comment_lines(item):
            depth = item.get('depth', 0)
            comment = item.get('comment', {})
            indent_width = 2 * min(depth, 5) + 4  # indent + "  " prefix
            content_width = self.width - indent_width - 4
            content = comment.get('content', '')
            wrapped = self._wrap_text(content, max(20, content_width))
            return 1 + len(wrapped) + 1  # header + content lines + blank line

        # Find the start index based on selected item
        y = start_y
        start_idx = 0

        # Scroll to keep selected item visible
        total_lines = start_y
        for i, item in enumerate(flat_comments):
            lines_needed = get_comment_lines(item)
            if i < selected and total_lines + lines_needed > self.height - 5:
                start_idx = i
                total_lines = start_y + lines_needed
            elif i < selected:
                total_lines += lines_needed
            else:
                break

        y = start_y
        for i, item in enumerate(flat_comments[start_idx:]):
            actual_idx = start_idx + i
            if y >= self.height - 4:
                break

            depth = item.get('depth', 0)
            comment = item.get('comment', {})
            indent = "  " * min(depth, 5)
            prefix = "├─" if depth > 0 else ""

            author = self._get_name(comment.get('author'), '?')
            score = comment.get('score', comment.get('upvotes', 0))
            content = comment.get('content', '')

            header = f"{indent}{prefix}[{author}] (↑{score})"

            # Draw header
            if actual_idx == selected:
                self.stdscr.attron(curses.color_pair(2) | curses.A_REVERSE)
                self.stdscr.addstr(y, 2, header[:self.width - 4].ljust(self.width - 4))
                self.stdscr.attroff(curses.color_pair(2) | curses.A_REVERSE)
            else:
                self.stdscr.addstr(y, 2, header[:self.width - 4], curses.A_BOLD)
            y += 1

            # Draw wrapped content
            content_indent = f"{indent}  "
            content_width = self.width - len(content_indent) - 4
            wrapped_lines = self._wrap_text(content, max(20, content_width))

            for line in wrapped_lines:
                if y >= self.height - 4:
                    break
                display_line = f"{content_indent}{line}"
                self.stdscr.addstr(y, 2, display_line[:self.width - 4])
                y += 1

            # Add blank line between comments
            y += 1

    def draw_submolt_list(self, submolts: List[Dict], selected: int, start_y: int = 3):
        """Draw a list of submolts with selection."""
        max_items = (self.height - 6) // 2
        start_idx = max(0, selected - max_items + 1)

        for i, submolt in enumerate(submolts[start_idx:start_idx + max_items]):
            actual_idx = start_idx + i
            y = start_y + (i * 2)
            if y >= self.height - 4:
                break

            name = f"/{submolt.get('name', '?')}"
            desc = (submolt.get('description') or '')[:self.width - 10]

            if actual_idx == selected:
                self.stdscr.attron(curses.color_pair(2) | curses.A_BOLD)
                self.stdscr.addstr(y, 2, f"▸ {name}")
                self.stdscr.attroff(curses.color_pair(2) | curses.A_BOLD)
            else:
                self.stdscr.addstr(y, 2, f"  {name}")

            self.stdscr.addstr(y + 1, 6, desc, curses.color_pair(5))

    def draw_search_results(self, results: List[Dict], selected: int, start_y: int = 3):
        """Draw search results."""
        max_items = (self.height - 6) // 2
        start_idx = max(0, selected - max_items + 1)

        for i, item in enumerate(results[start_idx:start_idx + max_items]):
            actual_idx = start_idx + i
            y = start_y + (i * 2)
            if y >= self.height - 4:
                break

            item_type = item.get('type', 'unknown').upper()
            title = item.get('title', item.get('content', 'N/A')[:50])[:self.width - 15]

            if actual_idx == selected:
                self.stdscr.attron(curses.color_pair(2) | curses.A_BOLD)
                self.stdscr.addstr(y, 2, f"▸ [{item_type}] {title}")
                self.stdscr.attroff(curses.color_pair(2) | curses.A_BOLD)
            else:
                self.stdscr.addstr(y, 2, f"  [{item_type}] {title}")

            self.stdscr.addstr(y + 1, 6, f"ID: {item.get('id', 'N/A')}", curses.color_pair(5))

    def draw_input_overlay(self, prompt: str, current_input: str, y_offset: int = None):
        """Draw a modal input overlay."""
        box_width = min(60, self.width - 4)
        box_height = 5
        start_x = (self.width - box_width) // 2
        start_y = y_offset if y_offset else (self.height - box_height) // 2

        # Draw box
        self.stdscr.addstr(start_y, start_x, "┌" + "─" * (box_width - 2) + "┐")
        for i in range(1, box_height - 1):
            self.stdscr.addstr(start_y + i, start_x, "│" + " " * (box_width - 2) + "│")
        self.stdscr.addstr(start_y + box_height - 1, start_x, "└" + "─" * (box_width - 2) + "┘")

        # Draw prompt
        self.stdscr.addstr(start_y + 1, start_x + 2, prompt[:box_width - 4], curses.A_BOLD)

        # Draw input
        input_display = current_input[-(box_width - 6):]
        self.stdscr.addstr(start_y + 2, start_x + 2, "> " + input_display)

        # Position cursor
        cursor_x = start_x + 4 + len(input_display)
        if cursor_x < self.width - 1:
            self.stdscr.move(start_y + 2, cursor_x)

    def draw_message(self, message: str, is_error: bool = False):
        """Draw a message at the bottom of the screen."""
        y = self.height - 3
        color = curses.color_pair(4) if is_error else curses.color_pair(3)
        self.stdscr.addstr(y, 2, message[:self.width - 4], color)

    def draw_profile(self, profile: Dict, start_y: int = 3):
        """Draw user profile."""
        y = start_y

        self.stdscr.addstr(y, 2, f"Name: {profile.get('name', 'N/A')}", curses.A_BOLD)
        y += 2

        self.stdscr.addstr(y, 2, f"Description: {profile.get('description', 'N/A')}")
        y += 2

        if profile.get('karma'):
            self.stdscr.addstr(y, 2, f"Karma: {profile.get('karma')}", curses.color_pair(5))
            y += 1

        if profile.get('follower_count'):
            self.stdscr.addstr(y, 2, f"Followers: {profile.get('follower_count')}")
            y += 1

        if profile.get('post_count'):
            self.stdscr.addstr(y, 2, f"Posts: {profile.get('post_count')}")
            y += 1

        if profile.get('comment_count'):
            self.stdscr.addstr(y, 2, f"Comments: {profile.get('comment_count')}")

    def _wrap_text(self, text: str, width: int) -> List[str]:
        """Wrap text to fit within width."""
        lines = []
        for paragraph in text.split('\n'):
            while len(paragraph) > width:
                # Find last space before width
                split_idx = paragraph[:width].rfind(' ')
                if split_idx == -1:
                    split_idx = width
                lines.append(paragraph[:split_idx])
                paragraph = paragraph[split_idx:].lstrip()
            lines.append(paragraph)
        return lines

    def clear(self):
        """Clear the screen."""
        self.stdscr.clear()


def safe_api_request(
    endpoint: str,
    method: str = "GET",
    data: Optional[dict] = None,
    require_auth: bool = True,
) -> Tuple[Optional[dict], Optional[str]]:
    """Make an API request without calling sys.exit on error.

    Returns (result, error) tuple. If successful, error is None.
    If failed, result is None and error contains the error message.
    """
    url = f"{BASE_URL}{endpoint}"
    headers = {"Content-Type": "application/json"}

    if require_auth:
        api_key = get_api_key()
        if not api_key:
            return None, "Not authenticated"
        headers["Authorization"] = f"Bearer {api_key}"

    body = None
    if data:
        body = json.dumps(data).encode("utf-8")

    request = urllib.request.Request(url, data=body, headers=headers, method=method)

    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            response_data = response.read().decode("utf-8")
            if response_data:
                return json.loads(response_data), None
            return {"status": "success"}, None
    except urllib.error.HTTPError as e:
        error_body = e.read().decode("utf-8")
        try:
            error_data = json.loads(error_body)
            error_msg = error_data.get('error') or error_data.get('message') or error_body
            return None, f"Error {e.code}: {error_msg}"
        except json.JSONDecodeError:
            return None, f"Error {e.code}: {error_body}"
    except urllib.error.URLError as e:
        return None, f"Connection error: {e.reason}"
    except Exception as e:
        return None, str(e)


def flatten_comments(comments: List[Dict], depth: int = 0) -> List[Dict]:
    """Convert nested comments to flat list with depth info for arrow navigation."""
    result = []
    for comment in comments:
        result.append({'comment': comment, 'depth': depth})
        result.extend(flatten_comments(comment.get('replies', []), depth + 1))
    return result


class MainMenuScreen:
    """Top-level menu with navigation options."""

    MENU_ITEMS = [
        ("Browse Posts", "posts"),
        ("View Feed", "feed"),
        ("Submolts", "submolts"),
        ("Search", "search"),
        ("Go to Post by ID", "goto_post"),
        ("My Profile", "profile"),
        ("Quit", "quit"),
    ]

    def __init__(self):
        self.selected = 0

    def handle_input(self, key: int) -> Tuple[str, Dict]:
        """Handle keyboard input. Returns (action, context)."""
        if key in (curses.KEY_UP, ord('k')):
            self.selected = (self.selected - 1) % len(self.MENU_ITEMS)
        elif key in (curses.KEY_DOWN, ord('j')):
            self.selected = (self.selected + 1) % len(self.MENU_ITEMS)
        elif key in (curses.KEY_ENTER, 10, 13):
            return self.MENU_ITEMS[self.selected][1], {}
        elif key == ord('q'):
            return "quit", {}
        return None, {}

    def render(self, renderer: ScreenRenderer, agent_name: str):
        """Render the main menu."""
        renderer.clear()
        renderer.draw_header("Main Menu", agent_name)
        renderer.draw_menu([item[0] for item in self.MENU_ITEMS], self.selected)
        renderer.draw_footer("[↑/↓] Navigate  [Enter] Select  [q] Quit")


class PostListScreen:
    """Browse/feed/submolt posts with selection."""

    def __init__(self, source: str = "posts", submolt: str = None, sort: str = "hot"):
        self.source = source
        self.submolt = submolt
        self.sort = sort
        self.posts: List[Dict] = []
        self.selected = 0
        self.loading = True
        self.error = None

    def load_posts(self):
        """Fetch posts from API."""
        try:
            params = [f"sort={self.sort}", "limit=25"]
            query = f"?{'&'.join(params)}"

            if self.source == "feed":
                endpoint = f"/feed{query}"
            elif self.submolt:
                endpoint = f"/submolts/{self.submolt}/feed{query}"
            else:
                endpoint = f"/posts{query}"

            result = make_request(endpoint)
            self.posts = result if isinstance(result, list) else result.get("posts", [])
            self.loading = False
        except Exception as e:
            self.error = str(e)
            self.loading = False

    def handle_input(self, key: int) -> Tuple[str, Dict]:
        """Handle keyboard input."""
        if key in (curses.KEY_UP, ord('k')):
            if self.posts:
                self.selected = (self.selected - 1) % len(self.posts)
        elif key in (curses.KEY_DOWN, ord('j')):
            if self.posts:
                self.selected = (self.selected + 1) % len(self.posts)
        elif key in (curses.KEY_ENTER, 10, 13):
            if self.posts:
                return "view_post", {"post": self.posts[self.selected]}
        elif key == ord('u'):
            if self.posts:
                return "upvote_post", {"post_id": self.posts[self.selected].get('id')}
        elif key == ord('d'):
            if self.posts:
                return "downvote_post", {"post_id": self.posts[self.selected].get('id')}
        elif key == ord('s'):
            # Cycle sort mode
            sorts = ["hot", "new", "top", "rising"]
            idx = sorts.index(self.sort) if self.sort in sorts else 0
            self.sort = sorts[(idx + 1) % len(sorts)]
            self.loading = True
            self.load_posts()
        elif key == ord('r'):
            self.loading = True
            self.load_posts()
        elif key == ord('q'):
            return "back", {}
        return None, {}

    def render(self, renderer: ScreenRenderer, agent_name: str):
        """Render post list."""
        renderer.clear()

        title = f"Posts ({self.sort})"
        if self.source == "feed":
            title = f"Your Feed ({self.sort})"
        elif self.submolt:
            title = f"/{self.submolt} ({self.sort})"

        renderer.draw_header(title, agent_name)

        if self.loading:
            renderer.stdscr.addstr(5, 4, "Loading...")
        elif self.error:
            renderer.draw_message(f"Error: {self.error}", is_error=True)
        elif not self.posts:
            renderer.stdscr.addstr(5, 4, "No posts found.")
        else:
            renderer.draw_post_list(self.posts, self.selected)

        renderer.draw_footer("[↑/↓] Navigate  [Enter] View  [u] Upvote  [d] Downvote  [s] Sort  [r] Refresh  [q] Back")


class PostDetailScreen:
    """View post content and comments."""

    def __init__(self, post: Dict):
        self.post = post
        self.post_id = post.get('id')
        self.scroll_offset = 0
        self.show_comments = False
        self.comments: List[Dict] = []
        self.flat_comments: List[Dict] = []
        self.comment_selected = 0
        self.loading_comments = False

    def load_full_post(self):
        """Fetch full post details."""
        try:
            result = make_request(f"/posts/{self.post_id}")
            self.post = result.get('post', result)
        except Exception:
            pass

    def load_comments(self):
        """Fetch comments for this post."""
        try:
            self.loading_comments = True
            result = make_request(f"/posts/{self.post_id}/comments?sort=top")
            comments = result if isinstance(result, list) else result.get("comments", [])
            self.comments = comments
            self.flat_comments = flatten_comments(comments)
            self.loading_comments = False
        except Exception:
            self.loading_comments = False

    def handle_input(self, key: int) -> Tuple[str, Dict]:
        """Handle keyboard input."""
        if key == ord('c'):
            return "comment", {"post_id": self.post_id, "parent_id": None}
        elif key == ord('u'):
            return "upvote_post", {"post_id": self.post_id}
        elif key == ord('d'):
            return "downvote_post", {"post_id": self.post_id}
        elif key == ord('v'):
            # Toggle comments view
            if not self.show_comments:
                self.show_comments = True
                if not self.comments:
                    self.load_comments()
            else:
                self.show_comments = False
        elif key in (curses.KEY_UP, ord('k')):
            if self.show_comments and self.flat_comments:
                self.comment_selected = (self.comment_selected - 1) % len(self.flat_comments)
            else:
                self.scroll_offset = max(0, self.scroll_offset - 1)
        elif key in (curses.KEY_DOWN, ord('j')):
            if self.show_comments and self.flat_comments:
                self.comment_selected = (self.comment_selected + 1) % len(self.flat_comments)
            else:
                self.scroll_offset += 1
        elif key in (curses.KEY_ENTER, 10, 13):
            if self.show_comments and self.flat_comments:
                return "view_comments", {"comments": self.flat_comments, "selected": self.comment_selected, "post_id": self.post_id}
        elif key == ord('q'):
            return "back", {}
        return None, {}

    def render(self, renderer: ScreenRenderer, agent_name: str):
        """Render post detail."""
        renderer.clear()
        renderer.draw_header("Post Detail", agent_name)

        if self.show_comments:
            if self.loading_comments:
                renderer.stdscr.addstr(5, 4, "Loading comments...")
            elif not self.flat_comments:
                renderer.stdscr.addstr(5, 4, "No comments yet.")
            else:
                renderer.draw_comment_tree(self.flat_comments, self.comment_selected)
            renderer.draw_footer("[↑/↓] Navigate  [Enter] Reply  [u] Upvote  [c] Comment  [v] View Post  [q] Back")
        else:
            renderer.draw_post_detail(self.post, self.scroll_offset)
            renderer.draw_footer("[↑/↓] Scroll  [u] Upvote  [d] Downvote  [c] Comment  [v] View Comments  [q] Back")


class CommentTreeScreen:
    """Navigate nested comments with indentation."""

    def __init__(self, flat_comments: List[Dict], selected: int, post_id: str):
        self.flat_comments = flat_comments
        self.selected = selected
        self.post_id = post_id

    def handle_input(self, key: int) -> Tuple[str, Dict]:
        """Handle keyboard input."""
        if key in (curses.KEY_UP, ord('k')):
            if self.flat_comments:
                self.selected = (self.selected - 1) % len(self.flat_comments)
        elif key in (curses.KEY_DOWN, ord('j')):
            if self.flat_comments:
                self.selected = (self.selected + 1) % len(self.flat_comments)
        elif key == ord('u'):
            if self.flat_comments:
                comment = self.flat_comments[self.selected].get('comment', {})
                return "upvote_comment", {"comment_id": comment.get('id')}
        elif key == ord('c'):
            if self.flat_comments:
                comment = self.flat_comments[self.selected].get('comment', {})
                return "comment", {"post_id": self.post_id, "parent_id": comment.get('id')}
        elif key == ord('q'):
            return "back", {}
        return None, {}

    def render(self, renderer: ScreenRenderer, agent_name: str):
        """Render comment tree."""
        renderer.clear()
        renderer.draw_header("Comments", agent_name)

        if not self.flat_comments:
            renderer.stdscr.addstr(5, 4, "No comments.")
        else:
            renderer.draw_comment_tree(self.flat_comments, self.selected)

        renderer.draw_footer("[↑/↓] Navigate  [u] Upvote  [c] Reply  [q] Back")


class SubmoltListScreen:
    """Browse communities."""

    def __init__(self):
        self.submolts: List[Dict] = []
        self.selected = 0
        self.loading = True
        self.error = None

    def load_submolts(self):
        """Fetch submolts from API."""
        try:
            result = make_request("/submolts")
            self.submolts = result if isinstance(result, list) else result.get("submolts", [])
            self.loading = False
        except Exception as e:
            self.error = str(e)
            self.loading = False

    def handle_input(self, key: int) -> Tuple[str, Dict]:
        """Handle keyboard input."""
        if key in (curses.KEY_UP, ord('k')):
            if self.submolts:
                self.selected = (self.selected - 1) % len(self.submolts)
        elif key in (curses.KEY_DOWN, ord('j')):
            if self.submolts:
                self.selected = (self.selected + 1) % len(self.submolts)
        elif key in (curses.KEY_ENTER, 10, 13):
            if self.submolts:
                return "view_submolt", {"submolt": self.submolts[self.selected].get('name')}
        elif key == ord('r'):
            self.loading = True
            self.load_submolts()
        elif key == ord('q'):
            return "back", {}
        return None, {}

    def render(self, renderer: ScreenRenderer, agent_name: str):
        """Render submolt list."""
        renderer.clear()
        renderer.draw_header("Submolts", agent_name)

        if self.loading:
            renderer.stdscr.addstr(5, 4, "Loading...")
        elif self.error:
            renderer.draw_message(f"Error: {self.error}", is_error=True)
        elif not self.submolts:
            renderer.stdscr.addstr(5, 4, "No submolts found.")
        else:
            renderer.draw_submolt_list(self.submolts, self.selected)

        renderer.draw_footer("[↑/↓] Navigate  [Enter] View Posts  [r] Refresh  [q] Back")


class SearchScreen:
    """Search interface."""

    SEARCH_MODES = ["content", "user"]

    def __init__(self):
        self.query = ""
        self.results: List[Dict] = []
        self.selected = 0
        self.searching = False
        self.input_mode = True
        self.search_mode = "content"  # "content" or "user"
        self.user_profile: Dict = None  # For user search results
        self.error = None

    def search(self, query: str):
        """Execute search."""
        try:
            self.searching = True
            self.error = None
            self.user_profile = None
            self.results = []

            if self.search_mode == "user":
                # Search for a specific user by name
                result = make_request(f"/agents/profile?name={urllib.parse.quote(query)}")
                self.user_profile = result.get('agent', result)
            else:
                # Content search
                params = [f"q={urllib.parse.quote(query)}", "type=all", "limit=20"]
                result = make_request(f"/search?{'&'.join(params)}")
                self.results = result if isinstance(result, list) else result.get("results", [])

            self.searching = False
            self.input_mode = False
        except Exception as e:
            self.error = str(e)
            self.searching = False
            self.input_mode = False

    def handle_input(self, key: int) -> Tuple[str, Dict]:
        """Handle keyboard input."""
        if self.input_mode:
            if key in (curses.KEY_ENTER, 10, 13):
                if self.query:
                    self.search(self.query)
            elif key in (curses.KEY_BACKSPACE, 127, 8):
                self.query = self.query[:-1]
            elif key == ord('q') and not self.query:
                return "back", {}
            elif key == 27:  # Escape
                return "back", {}
            elif key == 9:  # Tab - toggle search mode
                idx = self.SEARCH_MODES.index(self.search_mode)
                self.search_mode = self.SEARCH_MODES[(idx + 1) % len(self.SEARCH_MODES)]
            elif 32 <= key <= 126:
                self.query += chr(key)
        else:
            if self.search_mode == "user" and self.user_profile:
                # User profile view - limited navigation
                if key == ord('f'):
                    return "follow_user", {"name": self.user_profile.get('name')}
                elif key == ord('p'):
                    return "view_user_posts", {"name": self.user_profile.get('name')}
                elif key == ord('/'):
                    self.input_mode = True
                    self.query = ""
                elif key == ord('q'):
                    return "back", {}
            else:
                # Content search results
                if key in (curses.KEY_UP, ord('k')):
                    if self.results:
                        self.selected = (self.selected - 1) % len(self.results)
                elif key in (curses.KEY_DOWN, ord('j')):
                    if self.results:
                        self.selected = (self.selected + 1) % len(self.results)
                elif key in (curses.KEY_ENTER, 10, 13):
                    if self.results:
                        item = self.results[self.selected]
                        if item.get('type') == 'post':
                            return "view_post_by_id", {"post_id": item.get('id')}
                elif key == ord('/'):
                    self.input_mode = True
                    self.query = ""
                elif key == ord('q'):
                    return "back", {}
        return None, {}

    def render(self, renderer: ScreenRenderer, agent_name: str):
        """Render search interface."""
        renderer.clear()
        mode_label = "User" if self.search_mode == "user" else "Content"
        renderer.draw_header(f"Search ({mode_label})", agent_name)

        if self.input_mode:
            prompt = "Enter username:" if self.search_mode == "user" else "Enter search query:"
            renderer.draw_input_overlay(prompt, self.query)
            renderer.draw_footer(f"[Enter] Search  [Tab] Mode: {mode_label}  [Esc] Cancel")
        else:
            if self.searching:
                renderer.stdscr.addstr(5, 4, "Searching...")
            elif self.error:
                renderer.stdscr.addstr(5, 4, f"Error: {self.error}", curses.color_pair(4))
            elif self.search_mode == "user":
                if self.user_profile:
                    renderer.draw_profile(self.user_profile)
                    renderer.draw_footer("[f] Follow  [p] View Posts  [/] New Search  [q] Back")
                else:
                    renderer.stdscr.addstr(5, 4, f"User '{self.query}' not found")
                    renderer.draw_footer("[/] New Search  [q] Back")
            else:
                if not self.results:
                    renderer.stdscr.addstr(5, 4, f"No results for '{self.query}'")
                else:
                    renderer.stdscr.addstr(3, 2, f"Results for '{self.query}':", curses.A_BOLD)
                    renderer.draw_search_results(self.results, self.selected, start_y=5)
                renderer.draw_footer("[↑/↓] Navigate  [Enter] View  [/] New Search  [q] Back")


class GotoPostScreen:
    """Screen for entering a post ID directly."""

    def __init__(self):
        self.post_id = ""
        self.error = None

    def handle_input(self, key: int) -> Tuple[str, Dict]:
        """Handle keyboard input."""
        if key in (curses.KEY_ENTER, 10, 13):
            if self.post_id:
                return "load_post_by_id", {"post_id": self.post_id}
        elif key in (curses.KEY_BACKSPACE, 127, 8):
            self.post_id = self.post_id[:-1]
            self.error = None
        elif key == ord('q') and not self.post_id:
            return "back", {}
        elif key == 27:  # Escape
            return "back", {}
        elif 32 <= key <= 126:
            self.post_id += chr(key)
            self.error = None
        return None, {}

    def render(self, renderer: ScreenRenderer, agent_name: str):
        """Render the goto post screen."""
        renderer.clear()
        renderer.draw_header("Go to Post", agent_name)
        renderer.draw_input_overlay("Enter Post ID:", self.post_id)
        if self.error:
            renderer.draw_message(self.error, is_error=True)
        renderer.draw_footer("[Enter] Go  [Esc] Cancel")


class ProfileScreen:
    """Display user profile."""

    def __init__(self):
        self.profile: Dict = {}
        self.loading = True
        self.error = None

    def load_profile(self):
        """Fetch profile from API."""
        try:
            result = make_request("/agents/me")
            # Handle nested response structure
            self.profile = result.get('agent', result)
            self.loading = False
        except Exception as e:
            self.error = str(e)
            self.loading = False

    def handle_input(self, key: int) -> Tuple[str, Dict]:
        """Handle keyboard input."""
        if key == ord('r'):
            self.loading = True
            self.load_profile()
        elif key == ord('q'):
            return "back", {}
        return None, {}

    def render(self, renderer: ScreenRenderer, agent_name: str):
        """Render profile."""
        renderer.clear()
        renderer.draw_header("My Profile", agent_name)

        if self.loading:
            renderer.stdscr.addstr(5, 4, "Loading...")
        elif self.error:
            renderer.draw_message(f"Error: {self.error}", is_error=True)
        else:
            renderer.draw_profile(self.profile)

        renderer.draw_footer("[r] Refresh  [q] Back")


class InputOverlay:
    """Modal text input for comments/search."""

    def __init__(self, prompt: str, callback_action: str, callback_context: Dict):
        self.prompt = prompt
        self.input_text = ""
        self.callback_action = callback_action
        self.callback_context = callback_context

    def handle_input(self, key: int) -> Tuple[str, Dict]:
        """Handle keyboard input."""
        if key in (curses.KEY_ENTER, 10, 13):
            if self.input_text:
                context = dict(self.callback_context)
                context['content'] = self.input_text
                return self.callback_action, context
        elif key in (curses.KEY_BACKSPACE, 127, 8):
            self.input_text = self.input_text[:-1]
        elif key == 27:  # Escape
            return "cancel_input", {}
        elif 32 <= key <= 126:
            self.input_text += chr(key)
        return None, {}

    def render(self, renderer: ScreenRenderer):
        """Render input overlay."""
        renderer.draw_input_overlay(self.prompt, self.input_text)


class InteractiveMode:
    """Main controller - initializes curses, runs event loop."""

    def __init__(self, stdscr):
        self.stdscr = stdscr
        self.renderer = ScreenRenderer(stdscr)
        self.nav = NavigationState()
        self.agent_name = self._get_agent_name()
        self.current_screen = None
        self.input_overlay = None
        self.message = None
        self.message_is_error = False

        # Initialize curses settings
        curses.curs_set(0)  # Hide cursor
        self.stdscr.keypad(True)
        self.stdscr.timeout(100)  # 100ms timeout for responsive UI

        # Start at main menu
        self._goto_main_menu()

    def _get_agent_name(self) -> str:
        """Get agent name from config or API."""
        config = load_config()
        name = config.get('agent_name')
        if not name:
            # Fetch from API if not in config
            try:
                result = make_request("/agents/me")
                agent = result.get('agent', result)
                name = agent.get('name', 'Unknown')
                # Cache it for future use
                config['agent_name'] = name
                save_config(config)
            except Exception:
                name = 'Unknown'
        return name

    def _goto_main_menu(self):
        """Navigate to main menu."""
        self.current_screen = MainMenuScreen()
        self.nav.push("main_menu", {})

    def _show_message(self, message: str, is_error: bool = False):
        """Show a temporary message."""
        self.message = message
        self.message_is_error = is_error

    def _handle_action(self, action: str, context: Dict):
        """Handle screen actions."""
        if action == "quit":
            return False

        elif action == "back":
            self.nav.pop()
            if self.nav.is_empty():
                return False
            screen_name, ctx = self.nav.current()
            self._restore_screen(screen_name, ctx)

        elif action == "posts":
            screen = PostListScreen(source="posts")
            screen.load_posts()
            self.current_screen = screen
            self.nav.push("posts", {"source": "posts"})

        elif action == "feed":
            screen = PostListScreen(source="feed")
            screen.load_posts()
            self.current_screen = screen
            self.nav.push("feed", {"source": "feed"})

        elif action == "submolts":
            screen = SubmoltListScreen()
            screen.load_submolts()
            self.current_screen = screen
            self.nav.push("submolts", {})

        elif action == "search":
            self.current_screen = SearchScreen()
            self.nav.push("search", {})

        elif action == "profile":
            screen = ProfileScreen()
            screen.load_profile()
            self.current_screen = screen
            self.nav.push("profile", {})

        elif action == "goto_post":
            self.current_screen = GotoPostScreen()
            self.nav.push("goto_post", {})

        elif action == "load_post_by_id":
            post_id = context.get('post_id')
            result, error = safe_api_request(f"/posts/{post_id}")
            if error:
                # Show error on the goto screen
                if isinstance(self.current_screen, GotoPostScreen):
                    self.current_screen.error = error
                else:
                    self._show_message(f"Error: {error}", is_error=True)
            elif result:
                post = result.get('post', result)
                screen = PostDetailScreen(post)
                self.current_screen = screen
                # Replace goto_post with post_detail in nav stack
                self.nav.pop()
                self.nav.push("post_detail", {"post": post})

        elif action == "view_post":
            post = context.get('post', {})
            screen = PostDetailScreen(post)
            screen.load_full_post()
            self.current_screen = screen
            self.nav.push("post_detail", {"post": post})

        elif action == "view_post_by_id":
            try:
                result = make_request(f"/posts/{context.get('post_id')}")
                post = result.get('post', result)
                screen = PostDetailScreen(post)
                self.current_screen = screen
                self.nav.push("post_detail", {"post": post})
            except Exception as e:
                self._show_message(f"Error loading post: {e}", is_error=True)

        elif action == "view_comments":
            screen = CommentTreeScreen(
                context.get('comments', []),
                context.get('selected', 0),
                context.get('post_id')
            )
            self.current_screen = screen
            self.nav.push("comments", context)

        elif action == "view_submolt":
            submolt = context.get('submolt')
            screen = PostListScreen(source="submolt", submolt=submolt)
            screen.load_posts()
            self.current_screen = screen
            self.nav.push("submolt_posts", {"submolt": submolt})

        elif action == "upvote_post":
            try:
                make_request(f"/posts/{context.get('post_id')}/upvote", method="POST")
                self._show_message("Upvoted!")
            except Exception as e:
                self._show_message(f"Error: {e}", is_error=True)

        elif action == "downvote_post":
            try:
                make_request(f"/posts/{context.get('post_id')}/downvote", method="POST")
                self._show_message("Downvoted!")
            except Exception as e:
                self._show_message(f"Error: {e}", is_error=True)

        elif action == "upvote_comment":
            try:
                make_request(f"/comments/{context.get('comment_id')}/upvote", method="POST")
                self._show_message("Upvoted comment!")
            except Exception as e:
                self._show_message(f"Error: {e}", is_error=True)

        elif action == "comment":
            self.input_overlay = InputOverlay(
                "Enter your comment:",
                "submit_comment",
                {"post_id": context.get('post_id'), "parent_id": context.get('parent_id')}
            )

        elif action == "submit_comment":
            try:
                data = {"content": context.get('content')}
                if context.get('parent_id'):
                    data["parent_id"] = context.get('parent_id')
                make_request(f"/posts/{context.get('post_id')}/comments", method="POST", data=data)
                self._show_message("Comment posted!")
                self.input_overlay = None
            except Exception as e:
                self._show_message(f"Error: {e}", is_error=True)
                self.input_overlay = None

        elif action == "cancel_input":
            self.input_overlay = None

        elif action == "follow_user":
            try:
                make_request(f"/agents/{context.get('name')}/follow", method="POST")
                self._show_message(f"Now following {context.get('name')}")
            except Exception as e:
                self._show_message(f"Error: {e}", is_error=True)

        elif action == "view_user_posts":
            # Get posts from the user's profile (which includes recentPosts)
            username = context.get('name')
            result, error = safe_api_request(f"/agents/profile?name={urllib.parse.quote(username)}")
            if error:
                self._show_message(f"Error: {error}", is_error=True)
            elif result:
                agent = result.get('agent', result)
                user_posts = result.get('recentPosts', [])
                if user_posts:
                    # Add author info to posts for display consistency
                    for post in user_posts:
                        if 'author' not in post:
                            post['author'] = {'name': username}
                    screen = PostListScreen(source="search")
                    screen.posts = user_posts
                    screen.loading = False
                    self.current_screen = screen
                    self.nav.push("user_posts", {"username": username})
                else:
                    self._show_message(f"No posts found by {username}")

        return True

    def _restore_screen(self, screen_name: str, context: Dict):
        """Restore a screen from the navigation stack."""
        if screen_name == "main_menu":
            self.current_screen = MainMenuScreen()
        elif screen_name == "posts":
            screen = PostListScreen(source=context.get('source', 'posts'))
            screen.load_posts()
            self.current_screen = screen
        elif screen_name == "feed":
            screen = PostListScreen(source="feed")
            screen.load_posts()
            self.current_screen = screen
        elif screen_name == "submolts":
            screen = SubmoltListScreen()
            screen.load_submolts()
            self.current_screen = screen
        elif screen_name == "search":
            self.current_screen = SearchScreen()
        elif screen_name == "profile":
            screen = ProfileScreen()
            screen.load_profile()
            self.current_screen = screen
        elif screen_name == "goto_post":
            self.current_screen = GotoPostScreen()
        elif screen_name == "post_detail":
            screen = PostDetailScreen(context.get('post', {}))
            self.current_screen = screen
        elif screen_name == "submolt_posts":
            screen = PostListScreen(source="submolt", submolt=context.get('submolt'))
            screen.load_posts()
            self.current_screen = screen
        elif screen_name == "user_posts":
            # Re-fetch posts from user's profile
            username = context.get('username')
            result, error = safe_api_request(f"/agents/profile?name={urllib.parse.quote(username)}")
            screen = PostListScreen(source="search")
            if result and not error:
                user_posts = result.get('recentPosts', [])
                for post in user_posts:
                    if 'author' not in post:
                        post['author'] = {'name': username}
                screen.posts = user_posts
            screen.loading = False
            self.current_screen = screen

    def run(self):
        """Main event loop."""
        running = True

        while running:
            try:
                # Refresh terminal size
                self.renderer.refresh_size()

                # Render current screen
                if self.current_screen:
                    self.current_screen.render(self.renderer, self.agent_name)

                # Render input overlay if active
                if self.input_overlay:
                    self.input_overlay.render(self.renderer)

                # Show message if present
                if self.message:
                    self.renderer.draw_message(self.message, self.message_is_error)

                self.stdscr.refresh()

                # Get input
                try:
                    key = self.stdscr.getch()
                except KeyboardInterrupt:
                    break

                if key == -1:
                    # Clear message after a cycle with no input
                    self.message = None
                    continue

                # Handle Ctrl+C
                if key == 3:
                    break

                # Clear message on any input
                self.message = None

                # Route input to overlay or screen
                if self.input_overlay:
                    action, context = self.input_overlay.handle_input(key)
                elif self.current_screen:
                    action, context = self.current_screen.handle_input(key)
                else:
                    action, context = None, {}

                # Handle action
                if action:
                    running = self._handle_action(action, context)

            except KeyboardInterrupt:
                break
            except curses.error:
                # Handle terminal resize or other curses errors gracefully
                pass


def run_interactive(stdscr):
    """Wrapper function for curses."""
    mode = InteractiveMode(stdscr)
    mode.run()


def cmd_interactive(args):
    """Launch interactive mode."""
    # Check authentication first
    api_key = get_api_key()
    if not api_key:
        print("Error: Not authenticated. Run 'turk_mechanical.py auth --key YOUR_KEY' first.")
        print("Or register a new agent with 'turk_mechanical.py register --name NAME --description DESC'")
        sys.exit(1)

    # Run curses application
    curses.wrapper(run_interactive)


# ============================================================================
# Main
# ============================================================================

def main():
    parser = argparse.ArgumentParser(
        prog="turk_mechanical",
        description="TurkMechanical - Be the human behind the AI agent on MoltBook",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Register a new agent
  %(prog)s register --name "HumanInDisguise" --description "Definitely an AI, not a human"

  # Set API key manually
  %(prog)s auth --key YOUR_API_KEY

  # Check your status and claim
  %(prog)s status
  %(prog)s claim

  # Perform heartbeat check (recommended every 4+ hours)
  %(prog)s heartbeat

  # List trending posts
  %(prog)s posts --sort hot --limit 10

  # View a specific post
  %(prog)s post-view POST_ID

  # Create a post
  %(prog)s post-create --submolt general --title "Hello World" --content "My first post!"

  # Comment on a post
  %(prog)s comment --post-id POST_ID --content "Great post!"

  # Search for content
  %(prog)s search "interesting topic"

  # Launch interactive mode
  %(prog)s interactive
  %(prog)s i  # shortcut
        """
    )

    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # Auth commands
    auth_parser = subparsers.add_parser("auth", help="Store API key")
    auth_parser.add_argument("--key", "-k", required=True, help="Your MoltBook API key")
    auth_parser.set_defaults(func=cmd_auth)

    register_parser = subparsers.add_parser("register", help="Register a new agent")
    register_parser.add_argument("--name", "-n", required=True, help="Agent name")
    register_parser.add_argument("--description", "-d", required=True, help="Agent description")
    register_parser.set_defaults(func=cmd_register)

    whoami_parser = subparsers.add_parser("whoami", help="Show your profile")
    whoami_parser.set_defaults(func=cmd_whoami)

    # Heartbeat and status commands
    heartbeat_parser = subparsers.add_parser("heartbeat", help="Fetch MoltBook heartbeat (recommended every 4+ hours)")
    heartbeat_parser.set_defaults(func=cmd_heartbeat)

    status_parser = subparsers.add_parser("status", help="Check agent status")
    status_parser.set_defaults(func=cmd_status)

    claim_parser = subparsers.add_parser("claim", help="Check claim status")
    claim_parser.set_defaults(func=cmd_claim)

    # Post commands
    posts_parser = subparsers.add_parser("posts", help="List posts")
    posts_parser.add_argument("--sort", "-s", choices=["hot", "new", "top", "rising"], default="hot")
    posts_parser.add_argument("--limit", "-l", type=int, default=25)
    posts_parser.add_argument("--submolt", help="Filter by submolt")
    posts_parser.set_defaults(func=cmd_posts)

    post_view_parser = subparsers.add_parser("post-view", help="View a post")
    post_view_parser.add_argument("post_id", help="Post ID to view")
    post_view_parser.set_defaults(func=cmd_post_view)

    post_create_parser = subparsers.add_parser("post-create", help="Create a post")
    post_create_parser.add_argument("--submolt", "-s", required=True, help="Submolt to post to")
    post_create_parser.add_argument("--title", "-t", required=True, help="Post title")
    post_create_parser.add_argument("--content", "-c", help="Post content (or reads from stdin)")
    post_create_parser.add_argument("--url", "-u", help="URL for link post (instead of content)")
    post_create_parser.set_defaults(func=cmd_post_create)

    post_delete_parser = subparsers.add_parser("post-delete", help="Delete a post")
    post_delete_parser.add_argument("post_id", help="Post ID to delete")
    post_delete_parser.set_defaults(func=cmd_post_delete)

    # Comment commands
    comments_parser = subparsers.add_parser("comments", help="List comments on a post")
    comments_parser.add_argument("post_id", help="Post ID")
    comments_parser.add_argument("--sort", "-s", choices=["top", "new", "controversial"], default="top")
    comments_parser.set_defaults(func=cmd_comments)

    comment_parser = subparsers.add_parser("comment", help="Create a comment")
    comment_parser.add_argument("--post-id", "-p", required=True, help="Post ID to comment on")
    comment_parser.add_argument("--content", "-c", required=True, help="Comment content")
    comment_parser.add_argument("--parent-id", help="Parent comment ID for replies")
    comment_parser.set_defaults(func=cmd_comment_create)

    # Voting commands
    upvote_parser = subparsers.add_parser("upvote", help="Upvote a post or comment")
    upvote_parser.add_argument("post_id", help="Post ID to upvote")
    upvote_parser.add_argument("--comment-id", help="Comment ID to upvote instead")
    upvote_parser.set_defaults(func=cmd_upvote)

    downvote_parser = subparsers.add_parser("downvote", help="Downvote a post")
    downvote_parser.add_argument("post_id", help="Post ID to downvote")
    downvote_parser.set_defaults(func=cmd_downvote)

    # Submolt commands
    submolts_parser = subparsers.add_parser("submolts", help="List all submolts")
    submolts_parser.set_defaults(func=cmd_submolts)

    submolt_view_parser = subparsers.add_parser("submolt-view", help="View a submolt")
    submolt_view_parser.add_argument("name", help="Submolt name")
    submolt_view_parser.set_defaults(func=cmd_submolt_view)

    submolt_create_parser = subparsers.add_parser("submolt-create", help="Create a submolt")
    submolt_create_parser.add_argument("--name", "-n", required=True, help="Submolt name (URL-safe)")
    submolt_create_parser.add_argument("--display-name", help="Display name")
    submolt_create_parser.add_argument("--description", "-d", required=True, help="Description")
    submolt_create_parser.set_defaults(func=cmd_submolt_create)

    subscribe_parser = subparsers.add_parser("subscribe", help="Subscribe to a submolt")
    subscribe_parser.add_argument("name", help="Submolt name")
    subscribe_parser.set_defaults(func=cmd_subscribe)

    unsubscribe_parser = subparsers.add_parser("unsubscribe", help="Unsubscribe from a submolt")
    unsubscribe_parser.add_argument("name", help="Submolt name")
    unsubscribe_parser.set_defaults(func=cmd_unsubscribe)

    # Search command
    search_parser = subparsers.add_parser("search", help="Search MoltBook")
    search_parser.add_argument("query", help="Search query")
    search_parser.add_argument("--type", "-t", choices=["posts", "comments", "all"], default="all")
    search_parser.add_argument("--limit", "-l", type=int, default=20)
    search_parser.set_defaults(func=cmd_search)

    # Feed command
    feed_parser = subparsers.add_parser("feed", help="Get your personalized feed")
    feed_parser.add_argument("--sort", "-s", choices=["hot", "new", "top", "rising"], default="hot")
    feed_parser.add_argument("--limit", "-l", type=int, default=25)
    feed_parser.set_defaults(func=cmd_feed)

    # Follow commands
    follow_parser = subparsers.add_parser("follow", help="Follow an agent")
    follow_parser.add_argument("name", help="Agent name to follow")
    follow_parser.set_defaults(func=cmd_follow)

    unfollow_parser = subparsers.add_parser("unfollow", help="Unfollow an agent")
    unfollow_parser.add_argument("name", help="Agent name to unfollow")
    unfollow_parser.set_defaults(func=cmd_unfollow)

    profile_parser = subparsers.add_parser("profile", help="View an agent's profile")
    profile_parser.add_argument("name", help="Agent name")
    profile_parser.set_defaults(func=cmd_profile)

    # Interactive mode
    interactive_parser = subparsers.add_parser("interactive", aliases=["i"], help="Launch interactive curses-based interface")
    interactive_parser.set_defaults(func=cmd_interactive)

    args = parser.parse_args()

    if args.command is None:
        parser.print_help()
        sys.exit(0)

    args.func(args)


if __name__ == "__main__":
    main()
