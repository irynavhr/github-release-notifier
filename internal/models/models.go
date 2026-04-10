package models

import "time"

type Subscription struct {
	ID           int64     `json:"id" db:"id"`
	Email        string    `json:"email" db:"email"`
	RepoFullName string    `json:"repo_full_name" db:"repo_full_name"`
	LastSeenTag  string    `json:"last_seen_tag" db:"last_seen_tag"`
	Active       bool      `json:"active" db:"active"`
	CreatedAt    time.Time `json:"created_at" db:"created_at"`
	UpdatedAt    time.Time `json:"updated_at" db:"updated_at"`
}

type CreateSubscriptionRequest struct {
	Email string `json:"email"`
	Repo  string `json:"repo"`
}

type SubscribeResponse struct {
	Message string `json:"message"`
}

type UnsubscribeResponse struct {
	Message string `json:"message"`
}

type ErrorResponse struct {
	Error string `json:"error"`
}

type Release struct {
	TagName     string    `json:"tag_name"`
	Name        string    `json:"name"`
	HTMLURL     string    `json:"html_url"`
	Body        string    `json:"body"`
	PublishedAt time.Time `json:"published_at"`
}

type GitHubRepo struct {
	ID       int64  `json:"id"`
	FullName string `json:"full_name"`
	Name     string `json:"name"`
}
