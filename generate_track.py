import pygame
import sys

def create_test_track(filename="test_track.png"):
    pygame.init()
    width, height = 1500, 800
    screen = pygame.Surface((width, height))
    
    # Fill background with Black (Wall)
    screen.fill((0, 0, 0))
    
    # Draw White Track (Road)
    # Simple Oval
    pygame.draw.ellipse(screen, (255, 255, 255), (100, 100, 1300, 600), 100)
    
    # Save
    pygame.image.save(screen, filename)
    print(f"Created {filename}")

if __name__ == "__main__":
    create_test_track()
