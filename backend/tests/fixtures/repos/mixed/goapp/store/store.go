package store

// Store keeps users in memory.
type Store struct {
	users map[string]string
}

// New creates an empty store.
func New() *Store {
	return &Store{users: map[string]string{}}
}

// Get returns a user by name.
func (s *Store) Get(name string) string {
	return s.lookup(name)
}

func (s *Store) lookup(name string) string {
	return s.users[name]
}
