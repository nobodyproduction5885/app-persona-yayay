document.addEventListener('DOMContentLoaded', function() {
    console.log('Main.js loaded successfully!');

    // Theme toggle functionality
    const themeButton = document.getElementById('theme-button');
    const themeIcon = document.getElementById('theme-icon');
    const body = document.body;

    const currentTheme = localStorage.getItem('theme') || 'light';
    body.setAttribute('data-theme', currentTheme);
    updateThemeIcon(currentTheme);

    if (themeButton) {
        themeButton.addEventListener('click', function() {
            const existing = body.getAttribute('data-theme');
            const nextTheme = existing === 'light' ? 'dark' : 'light';
            body.setAttribute('data-theme', nextTheme);
            localStorage.setItem('theme', nextTheme);
            updateThemeIcon(nextTheme);
        });
    }

    function updateThemeIcon(theme) {
        if (!themeIcon) {
            return;
        }
        themeIcon.className = theme === 'dark' ? 'fas fa-sun me-1' : 'fas fa-moon me-1';
    }

    // Initialize Bootstrap tooltips
    var tooltipTriggerList = [].slice.call(document.querySelectorAll('[data-bs-toggle="tooltip"]'));
    tooltipTriggerList.forEach(function(tooltipTriggerEl) {
        new bootstrap.Tooltip(tooltipTriggerEl);
    });

    // Initialize Bootstrap modals
    [].slice.call(document.querySelectorAll('[data-bs-toggle="modal"]')).forEach(function(modalTriggerEl) {
        new bootstrap.Modal(modalTriggerEl);
    });

    // Back to top button
    const backToTopButton = document.getElementById('backToTop');
    if (backToTopButton) {
        window.addEventListener('scroll', function() {
            if (window.pageYOffset > 200) {
                backToTopButton.style.display = 'block';
            } else {
                backToTopButton.style.display = 'none';
            }
        });

        backToTopButton.addEventListener('click', function() {
            window.scrollTo({ top: 0, behavior: 'smooth' });
        });
    }

    // Smooth scrolling for in-page anchors
    const anchorLinks = document.querySelectorAll('a[href^="#"]');
    anchorLinks.forEach(function(anchor) {
        const href = anchor.getAttribute('href');
        if (!href || href === '#' || anchor.dataset.bsToggle) {
            return;
        }
        anchor.addEventListener('click', function(event) {
            const target = document.querySelector(href);
            if (!target) {
                return;
            }
            event.preventDefault();
            target.scrollIntoView({ behavior: 'smooth', block: 'start' });
        });
    });

    // Reveal sections on scroll
    const revealSections = document.querySelectorAll('[data-reveal]');
    if ('IntersectionObserver' in window) {
        const observer = new IntersectionObserver(function(entries) {
            entries.forEach(function(entry) {
                if (entry.isIntersecting) {
                    entry.target.classList.add('is-visible');
                    observer.unobserve(entry.target);
                }
            });
        }, { threshold: 0.15, rootMargin: '0px 0px -10% 0px' });

        revealSections.forEach(function(section) {
            observer.observe(section);
        });
    } else {
        revealSections.forEach(function(section) {
            section.classList.add('is-visible');
        });
    }
});
