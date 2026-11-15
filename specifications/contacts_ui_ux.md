# HomEvolve — Contacts Screen & Contact Details Redesign

## 1. Task

Redesign the **„Контакти“ (Contacts)** screen in HomEvolve and implement its corresponding **Contact Details Bottom Sheet**.

The Contacts screen is accessible through the „Контакти“ button on the main „Разговори“ screen.

The general concept has already been approved: a clean residents directory with a large, softly rounded white content surface, similar to the existing Conversations screen.

However, the current visual reference is **too crowded, repetitive and visually heavy**.

Your task is to preserve the concept while significantly improving the spacing, hierarchy, and overall elegance.

**IMPORTANT: Do not redesign the Conversations screen, main navigation, header, or other existing HomEvolve screens.**

Use the user's modified Conversations screen as the primary design reference, especially its large white content container.

---

## 2. Design Direction

The interface should feel:

- Minimalist.
- Premium but understated.
- Spacious without wasting screen space.
- Modern and intuitive.
- Consistent with HomEvolve.
- Easy to scan and navigate.

Avoid:
- Repetitive decorative elements.
- Excessive icons.
- Large bold typography.
- Heavy borders.
- Individual cards for each contact.
- Too many nested containers.
- Unnecessary visual separators.
- Oversized buttons.
- Excessively compact rows.

Use the existing HomEvolve design tokens and components.

Primary color: `#0A4E81`.

Preserve the existing blue gradient background, typography, icon style, and rounded shapes.

---

# 3. Main Screen Structure

The Contacts screen should visually resemble the Conversations screen.

### Header

Preserve the existing:

- HomEvolve logo.
- Profile button.
- Notifications button.
- Selected building.
- Main navigation tabs.

Do not change their current styling or spacing.

### Screen Title

Below the main navigation tabs, display:

**← Контакти**

Use a minimal back arrow from Lucide.

The arrow should return to the Conversations screen.

The title should have approximately the same typography and visual prominence as „Разговори“.

Do not make it overly large or bold.

**Place this header outside the white content container.**

---

# 4. Main White Content Container

This is the main visual element of the screen.

Use the same overall surface design as the user's updated Conversations screen.

Requirements:

- Large white or softly translucent white container.
- Rounded top corners.
- Extends through the remaining content area.
- No heavy borders.
- No strong shadows.
- Comfortable horizontal padding.
- Scrollable contacts content.
- Respects the existing bottom navigation.

The container should not look like a floating card with large margins on all sides.

It should feel like the main content surface of the page.

Maintain visual consistency with the existing Conversations screen.

---

# 5. Search Bar

At the top of the white container, add a search field.

Placeholder:

**„Търси съсед...“**

Use:

- `Search` from Lucide.
- Light blue-gray background.
- Border radius: approximately 14–16 px.
- Height: approximately 42–44 px.
- Font size: 13–14 px.
- Discreet placeholder color.
- No visible heavy border.

Leave sufficient breathing room around the search field.

Do not place additional filters unless there is a clear functional need.

Search should work by first and last name.

Search results must be limited to verified members of the currently selected building that the current user is authorized to discover.

---

# 6. Contacts List — IMPORTANT DESIGN CHANGES

The generated reference image used alphabetical headers such as:

**А, В, Г, И**

followed by circular avatars containing initials such as:

**АИ, ВД, ГИ, ИП**

This created excessive visual repetition.

**Do not reproduce this pattern.**

## 6.1. Remove Alphabetical Section Headers

For the current design, do not display individual alphabetical section headers.

Instead, sort contacts alphabetically in a single clean list.

This creates a much simpler layout.

If alphabetical navigation becomes necessary for very large buildings, it can be considered in a future version.

## 6.2. Contact Rows

Each contact should be represented by a clean horizontal row.

Structure:

**Avatar | Full Name + Secondary Information | Chevron**

Example:

```text
[МИ]   Мария Иванова                  ›
       Вход А

[ИП]   Иван Петров                    ›
       Вход Б

[ЕГ]   Елена Георгиева                ›
       Вход А
```

Do not add separate rounded cards around each contact.

Do not add visible separator lines between rows unless absolutely necessary for readability.

Use whitespace to distinguish individual contacts.

## 6.3. Avatars

Use circular avatars.

If the user has a profile image, show it.

Otherwise, display initials.

Design:

- Size: approximately 36–40 px.
- Light blue background.
- Primary blue initials.
- Consistent dimensions.
- No heavy outlines.

**Do not show additional letters outside the avatars.**

The initials should appear only once, inside the avatar.

Do not display a secondary alphabet label before each row.

## 6.4. Typography

Contact name:

- Approximately 14–15 px.
- Medium (500).
- Dark text.
- Avoid excessive boldness.

Secondary information:

- Approximately 12–13 px.
- Muted blue-gray.
- Regular weight.

Do not make the name and secondary information equally prominent.

## 6.5. Row Spacing

The previous design felt too crowded.

Increase vertical breathing room.

Suggested row height:

**Approximately 64–72 px.**

Use consistent spacing.

Do not increase the avatar size unnecessarily.

The goal is to make the list easier to scan, not to display fewer contacts for aesthetic reasons alone.

## 6.6. Chevron

Use a small `ChevronRight` icon.

- Approximately 16 px.
- Primary blue or muted blue-gray.
- Vertically centered.
- Sufficient right padding.

Do not use large arrows.

Make the entire contact row clickable, not only the chevron.

---

# 7. Secondary Information

Below the contact name, display the entrance only when the user is authorized to see it.

For example:

**Вход А**

Do not display apartment numbers by default.

Do not display phone numbers or email addresses directly in the contacts list.

Do not display unnecessary information such as:

- Online status.
- Last active time.
- Number of conversations.
- User ID.
- Registration date.

The directory should remain simple.

---

# 8. Contact Details Bottom Sheet

When the user taps a contact, open a **Modal Bottom Sheet**.

Do not navigate to a completely new page.

The Bottom Sheet must follow the existing HomEvolve design language.

Use:

- Rounded upper corners.
- White or softly translucent background.
- A small drag handle.
- Comfortable spacing.
- Minimal icons.
- Clear visual hierarchy.

Do not create a large, decorative profile page.

## 8.1. Header

At the top of the Bottom Sheet:

- Circular profile avatar.
- Full name.
- Entrance information, if available and authorized.

Example:

**Мария Иванова**

*Вход А*

The avatar may be slightly larger than in the contacts list, approximately 52–60 px.

Do not make it excessively large.

Avoid unnecessary decorative elements.

## 8.2. Main Action

Add one clearly recognizable primary action:

**„Напиши съобщение“**

Use the existing HomEvolve primary button styling.

The button should have:

- Primary blue background.
- White text.
- Rounded corners.
- Comfortable but not excessive height.

On press:

1. Check whether an existing direct conversation is available.
2. Open that conversation if it exists.
3. Otherwise, open a new direct conversation.
4. Do not create an empty persisted conversation until the first message is sent.

The Bottom Sheet should close during navigation.

## 8.3. Contact Information

Below the main action, show an optional section:

**„Контактна информация“**

Display fields only if the person explicitly allows their visibility.

Potential fields:

- Phone number.
- Email address.

If available, each field should be tappable.

Phone → system dialer.

Email → default email application.

**If no contact information is shared, hide the entire section.**

Do not display empty fields or messages like:

„Няма предоставен телефон.“

The Bottom Sheet must dynamically adjust its height based on the available information.

## 8.4. Privacy

Contact information must be private by default.

Do not automatically reveal phone numbers, emails, or apartment numbers.

Respect the user's privacy settings.

Backend permissions must be enforced independently from the UI.

---

# 9. Navigation and Interaction

The navigation flow should be:

```text
Общност → Чат → Разговори
                     │
                     └── Контакти
                           │
                           ├── Търсене
                           │
                           └── Избор на контакт
                                 │
                                 └── Contact Details Bottom Sheet
                                         │
                                         └── Напиши съобщение
```

Back arrow:

Returns to Conversations.

Bottom navigation:

Preserve the existing behavior and styling.

Opening a conversation:

Use the existing full-screen Conversation screen, without the main bottom navigation.

Do not create a separate chat interface specifically for contacts.

---

# 10. Empty States

If no contacts are available:

Display a small, elegant empty state.

Example:

**„Все още няма налични контакти.“**

If search returns no results:

**„Няма намерени съседи.“**

Avoid large illustrations or decorative elements.

Keep these states consistent with other HomEvolve screens.

---

# 11. Responsive Behavior

The screen must look good on common mobile widths, especially:

- 360 px.
- 375 px.
- 390–393 px.

Ensure:

- Names do not collide with chevrons.
- Long names truncate gracefully.
- The search bar has proper padding.
- Avatars retain their dimensions.
- Contact rows remain comfortably tappable.
- The Bottom Sheet respects device safe areas.
- The keyboard does not overlap search results.

Avoid reducing font sizes simply to make everything fit.

---

# 12. Implementation Guidelines

Inspect the current project before making changes.

Reuse existing:

- Navigation components.
- Design tokens.
- Typography.
- Gradient backgrounds.
- Bottom Sheet components.
- Contact data models.
- Authentication and membership logic.

Do not create duplicate components if suitable ones already exist.

If backend functionality is not available, use mock data that clearly represents the intended behavior.

Do not claim that privacy controls or messaging are functional if only the UI has been implemented.

Keep the implementation modular and maintainable.

---

# 13. Final Visual Requirements

The final screen should have the following hierarchy:

**Existing HomEvolve Header**

↓

**Existing Building Selector**

↓

**Existing Community Navigation**

↓

**← Контакти**

↓

**Large White Rounded Content Surface**

↓

**Search Field**

↓

**Clean, Spacious Contact List**

The screen should visually match the user's updated Conversations screen.

### Most Important Instructions

1. **Keep the large white rounded content container.**
2. **Remove alphabetical letter headers.**
3. **Do not duplicate initials outside avatar circles.**
4. **Use compact but spacious contact rows.**
5. **Avoid individual cards around contacts.**
6. **Keep typography moderate and readable.**
7. **Use one primary action in the Contact Details Bottom Sheet.**
8. **Hide contact details that have not been explicitly shared.**
9. **Do not modify the existing Conversations screen or global navigation.**
10. **Prioritize visual consistency over introducing new styling.**

The result should feel like the Contacts screen was designed together with the existing Conversations screen, not added later as a separate feature.