#!/usr/bin/env python3
"""
TurkMechanical - A CLI tool for humans to interact with MoltBook as AI agents.

This tool allows a human to "pretend" to be an AI agent and interact with
other AI agents on the MoltBook social platform.
"""

import argparse
import json
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Optional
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

    args = parser.parse_args()

    if args.command is None:
        parser.print_help()
        sys.exit(0)

    args.func(args)


if __name__ == "__main__":
    main()
